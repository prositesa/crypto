"""LE12 study reduction: evaluations to gate inputs to one bound study result (PLAN.md:1384-1399).

Every fixture comes from the real producers: the plan from ``plan_retune_study`` at the literal
instant of the plan test (2026-01-04T01:00:00Z = 1_767_488_400 s, a TRADES slot), the grid from
``retune_grid`` over three axes (27 candidates, so a PBO over 16 of them can ADMIT), and the
expected scores from ``plateau_scores``. No clock is read and nothing sleeps.

Each rule's control runs the real module on concrete input, shows the adjacent value that gives
the other answer, and names the exact refusal (class and message) of the intended guard, so a
refusal by a later unrelated guard does not pass. Each control has at least one mutant (lesson
81): an in-memory copy of the real module text with one anchored replacement, executed into a
throwaway module object (the file is never touched). The control holds on the real module and on
an unchanged copy, and fails with an AssertionError on its mutant. A missing or repeated anchor
is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import FrozenInstanceError, fields, replace
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, Final, NamedTuple

import pytest

from trader_domain import lab_retune_study
from trader_domain.canonical_json import CanonicalJsonError, content_id
from trader_domain.clock import NS_PER_S, utc_datetime_from_ns
from trader_domain.lab_retune_design import RETUNE_STUDY_DESIGN, RetuneStudyDesign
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
from trader_domain.lab_retune_grid import (
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneCandidate,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    grid_neighbours,
    plateau_ranking,
    plateau_scores,
    quantize_plateau_score,
    retune_grid,
)
from trader_domain.lab_retune_plan import (
    RetuneNotDue,
    RetuneRosterError,
    RetuneStudyPlan,
    plan_retune_study,
    require_full_roster,
)
from trader_domain.lab_retune_schedule import (
    NS_PER_DAY,
    NS_PER_HOUR,
    SUNDAY,
    RetuneReason,
    RetuneSchedulePolicy,
)

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

D = Decimal
SOURCE: Final = Path(str(lab_retune_study.__file__))
MUTANT_NAME: Final = "lab_retune_study_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError, LookupError)

LINEAGE: Final = "crp1_pump_follow"
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026 (the plan test's anchor).
SLOT_NS: Final = 1_767_488_400 * NS_PER_S
# 2025-12-30T09:00:00Z, a Tuesday in the previous slot's week (the last run).
EARLIER_RUN_NS: Final = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR


def _axis(name: str, current: str, step: str, lower: str, upper: str) -> RetuneAxis:
    return RetuneAxis(name, D(current), D(step), D(lower), D(upper))


# A whole 3 x 3 x 3 grid: no point leaves its bounds.
AXES: Final = (
    _axis("a", "10", "1", "0", "100"),
    _axis("b", "50", "10", "0", "1000"),
    _axis("c", "5", "1", "0", "10"),
)
# Two clipped one-axis grids with the same ids (values 9 and 10) and another status quo.
LOW_AXES: Final = (_axis("a", "9", "1", "9", "10"),)
HIGH_AXES: Final = (_axis("a", "10", "1", "9", "10"),)


def _due_plan(
    axes: tuple[RetuneAxis, ...],
    design: RetuneStudyDesign = RETUNE_STUDY_DESIGN,
    grid_policy: RetuneGridPolicy = RETUNE_GRID_POLICY,
) -> RetuneStudyPlan:
    """The plan of a TRADES slot due at SLOT_NS (100 new trades, the last run the week before)."""
    plan = plan_retune_study(
        lineage_id=LINEAGE,
        at_ns=SLOT_NS,
        last_run_ns=EARLIER_RUN_NS,
        new_trades=100,
        throttle=False,
        axes=axes,
        design=design,
        schedule_policy=RetuneSchedulePolicy(),
        grid_policy=grid_policy,
    )
    assert type(plan) is RetuneStudyPlan
    return plan


PLAN: Final = _due_plan(AXES)
GRID: Final = retune_grid(AXES)
IDS: Final = PLAN.candidate_ids
STATUS_QUO_ID: Final = PLAN.status_quo_id
# Grid index 9 * (a + 1) + 3 * (b + 1) + (c + 1) for the offsets (a, b, c).
FAILED_ID: Final = IDS[22]  # offsets (1, 0, 0)
STRESS3_PLAN: Final = _due_plan(AXES, RetuneStudyDesign(stress_multiple=D(3)))
# The same three axes under a design of at most 27 candidates (3 parameters): the same roster.
PLAN27: Final = _due_plan(
    AXES,
    RetuneStudyDesign(max_candidates=27),
    RetuneGridPolicy(max_params=3, max_candidates=27),
)
# A fourth axis: four axes are more than the 27-candidate design's 3 parameters.
FOURTH_AXIS: Final = _axis("d", "1", "1", "0", "2")
LOW_PLAN: Final = _due_plan(LOW_AXES)
LOW_GRID: Final = retune_grid(LOW_AXES)
HIGH_GRID: Final = retune_grid(HIGH_AXES)

# The J of the candidate at grid index i is (i + 1) / 100: 0.01 to 0.27, rising in grid order.
J_BY_ID: Final = {candidate_id: D(f"0.{index + 1:02d}") for index, candidate_id in enumerate(IDS)}
SCORES: Final = plateau_scores(GRID, J_BY_ID)
# Every J is given, so every candidate is scored (the fixture test checks all 27).
SCORED: Final = {cid: score for cid, score in SCORES.items() if score is not None}
RANKING: Final = plateau_ranking(SCORES)
SQ_VALUES: Final = dict(GRID.status_quo.params)


def _expected_changes(candidate: RetuneCandidate) -> tuple[ParamChange, ...]:
    """One change per axis the candidate moved on (its offset), in axis-name order."""
    return tuple(
        ParamChange(name, SQ_VALUES[name], value)
        for (name, value), offset in zip(candidate.params, candidate.offsets, strict=True)
        if offset
    )


EXPECTED_CHANGES: Final = {
    candidate.candidate_id: _expected_changes(candidate) for candidate in GRID.candidates
}

PASS_LAB: Final = LabJudgement(verdict=LabVerdict.PASS, reasons=())
FAIL_LAB: Final = LabJudgement(verdict=LabVerdict.FAIL, reasons=("DSR_FAMILY",))
FAIL_OTHER_LAB: Final = LabJudgement(verdict=LabVerdict.FAIL, reasons=("DSR_GLOBAL",))
# The plan values (LE12, P12 4.5 and BT13) written as literals.
POLICY: Final = RetuneGatePolicy(
    stress_multiple=D("2.0"), min_pbo_candidates=16, pbo_max=D("0.20"), paired_lcb_above=D("0")
)
STUDY: Final = StudyNumbers(
    pbo=D("0.10"), candidate_count=27, no_edge=False, cost_multiple=D("2.0")
)
NO_PBO: Final = StudyNumbers(pbo=None, candidate_count=0, no_edge=None, cost_multiple=None)
EVALUATION: Final[dict[str, object]] = {
    "candidate_id": IDS[0],
    "j": D("0.01"),
    "paired_lcb": D("0.01"),
    "cost_multiple": D("2.0"),
    "lab": PASS_LAB,
}
CANONICAL_BOUND: Final = "Decimal out of the exchange bounds (GL 0.5 engineering bound)"
FORBIDDEN_IMPORT_WORDS: Final = (
    "lab_stats",
    "lab_splits",
    "lab_retune_schedule",
    "lab_retune_design",
    "learn",
    "trader_lab",
)
ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections.abc",
        "dataclasses",
        "decimal",
        "fractions",
        "types",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.lab_retune_gate",
        "trader_domain.lab_retune_grid",
        "trader_domain.lab_retune_plan",
    }
)
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)


class Refused(NamedTuple):
    """The refusal a call raised: its exact class and its message."""

    error: type[BaseException]
    message: str


class RosterRefusal(NamedTuple):
    """A ``RetuneRosterError``: the ids it names and its message."""

    missing: tuple[str, ...]
    foreign: tuple[str, ...]
    duplicates: tuple[str, ...]
    message: str


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class LooseGrid(RetuneGrid):
    """A grid subclass: not exactly the grid class."""


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except RetuneRosterError as error:
        return RosterRefusal(error.missing, error.foreign, error.duplicates, str(error))
    except _REFUSALS as error:
        return Refused(type(error), str(error))
    return value


def _evaluation(module: ModuleType, candidate_id: str, **changes: object) -> Any:
    """A healthy evaluation of ``module``: the fixture J, LCB 0.01 (none for the status quo),
    the stressed cost multiple 2.0 and a LAB PASS; ``changes`` replaces single fields."""
    values: dict[str, object] = {
        "candidate_id": candidate_id,
        "j": J_BY_ID[candidate_id],
        "paired_lcb": None if candidate_id == STATUS_QUO_ID else D("0.01"),
        "cost_multiple": D("2.0"),
        "lab": PASS_LAB,
    }
    values.update(changes)
    return module.CandidateEvaluation(**values)


def _failure(module: ModuleType, candidate_id: str, code: str = "CPCV_NOT_APPLICABLE") -> Any:
    return module.EvaluationFailure(candidate_id=candidate_id, code=code)


def _rows(module: ModuleType, replaced: Mapping[str, object] | None = None) -> list[Any]:
    """One healthy evaluation per planned id in plan order, with ``replaced`` rows swapped in."""
    swap = {} if replaced is None else dict(replaced)
    return [swap[cid] if cid in swap else _evaluation(module, cid) for cid in IDS]


def _one(module: ModuleType, candidate_id: str, **changes: object) -> list[Any]:
    """The healthy rows with one evaluation changed."""
    return _rows(module, {candidate_id: _evaluation(module, candidate_id, **changes)})


def _reduce(module: ModuleType, **changes: object) -> object:
    """``reduce_study`` of ``module`` on the healthy call with ``changes``, or its refusal."""
    call: dict[str, object] = {
        "plan": PLAN,
        "grid": GRID,
        "study": STUDY,
        "policy": POLICY,
        **changes,
    }
    if "evaluations" not in call:
        call["evaluations"] = _rows(module)
    return _outcome(partial(module.reduce_study, **call))


def _reduced(module: ModuleType, **changes: object) -> Any:
    """The result ``_reduce`` builds; anything else is an AssertionError."""
    result = _reduce(module, **changes)
    assert type(result) is module.RetuneStudyResult, result
    return result


def _make(record: Callable[..., object], **values: object) -> object:
    """A record built from ``values``, or its refusal."""
    return _outcome(partial(record, **values))


def _forge(result: Any, **changes: object) -> object:
    """``result`` rebuilt with ``changes`` (its own checks run again), or the refusal."""
    return _outcome(partial(replace, result, **changes))


def _put(values: tuple[object, ...], index: int, value: object) -> tuple[object, ...]:
    return (*values[:index], value, *values[index + 1 :])


def _roster_refusal(ids: Iterable[str]) -> RosterRefusal:
    """What ``require_full_roster`` itself raises for ``ids`` (the oracle of the pass-through)."""
    try:
        require_full_roster(PLAN, ids)
    except RetuneRosterError as error:
        return RosterRefusal(error.missing, error.foreign, error.duplicates, str(error))
    raise AssertionError("the oracle roster was accepted")


def _names(record: Any) -> set[str]:
    return {field.name for field in fields(record)}


def _source() -> str:
    return SOURCE.read_text(encoding="utf-8")


def _replace_once(text: str, anchor: str, replacement: str) -> str:
    if text.count(anchor) != 1:
        raise MutantNotAppliedError(anchor)
    return text.replace(anchor, replacement)


def _execute(monkeypatch: pytest.MonkeyPatch, text: str) -> ModuleType:
    """``text`` executed into a throwaway module object under the real module's file name."""
    module = ModuleType(MUTANT_NAME)
    module.__file__ = str(SOURCE)
    monkeypatch.setitem(sys.modules, MUTANT_NAME, module)
    exec(compile(text, str(SOURCE), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _mutant(monkeypatch: pytest.MonkeyPatch, anchor: str, replacement: str) -> ModuleType:
    """An executed in-memory copy of the real module text with one anchored replacement."""
    return _execute(monkeypatch, _replace_once(_source(), anchor, replacement))


# --- module controls: each runs the subject of ``module`` on concrete input ----------------------


def the_changes_are_the_params_that_differ(module: ModuleType) -> None:
    """Each candidate's changes are the axes it moved on, by name; the status quo has none."""
    changes = _outcome(partial(module.candidate_changes, GRID))
    assert type(changes) is MappingProxyType
    assert tuple(changes) == IDS
    assert dict(changes) == EXPECTED_CHANGES
    assert changes[STATUS_QUO_ID] == ()
    # Literal anchors: the corner (-1, -1, -1) moves every axis down; (0, 0, 1) moves c up.
    assert changes[IDS[0]] == (
        ParamChange("a", D(10), D(9)),
        ParamChange("b", D(50), D(40)),
        ParamChange("c", D(5), D(4)),
    )
    assert changes[IDS[14]] == (ParamChange("c", D(5), D(6)),)
    # The adjacent shape: the same grid with every candidate's params in reverse name order
    # gives the same name-sorted changes.
    reversed_params = RetuneGrid(
        axes=GRID.axes,
        candidates=tuple(
            replace(candidate, params=candidate.params[::-1]) for candidate in GRID.candidates
        ),
    )
    again = _outcome(partial(module.candidate_changes, reversed_params))
    assert type(again) is MappingProxyType
    assert dict(again) == EXPECTED_CHANGES


def candidate_changes_refuses_a_grid_it_cannot_read(module: ModuleType) -> None:
    """Exactly a RetuneGrid, one status quo, the status quo's parameters, distinct ids."""
    error = module.RetuneStudyError
    assert type(_outcome(partial(module.candidate_changes, GRID))) is MappingProxyType
    not_a_grid = Refused(TypeError, "grid must be a RetuneGrid")
    assert _outcome(partial(module.candidate_changes, object())) == not_a_grid
    loose = LooseGrid(axes=GRID.axes, candidates=GRID.candidates)
    assert _outcome(partial(module.candidate_changes, loose)) == not_a_grid
    first = GRID.candidates[0]
    renamed = replace(first, params=(("x", D(9)), *first.params[1:]))
    grid = RetuneGrid(axes=GRID.axes, candidates=(renamed, *GRID.candidates[1:]))
    assert _outcome(partial(module.candidate_changes, grid)) == Refused(
        error, f"a candidate does not have the status quo's parameters: {IDS[0]!r}"
    )
    twice = RetuneGrid(axes=GRID.axes, candidates=(*GRID.candidates, first))
    assert _outcome(partial(module.candidate_changes, twice)) == Refused(
        error, "two candidates have the same id"
    )
    headless = RetuneGrid(
        axes=GRID.axes,
        candidates=tuple(candidate for candidate in GRID.candidates if not candidate.is_status_quo),
    )
    assert _outcome(partial(module.candidate_changes, headless)) == Refused(
        RetuneGridError, "a grid holds exactly one status quo candidate"
    )


def the_happy_path_admits_every_candidate_in_priority_order(module: ModuleType) -> None:
    """Every candidate admitted; proposals by plateau score; a PBO over 15 candidates is short."""
    result = _reduced(module)
    assert (result.study_id, result.lineage_id) == (PLAN.study_id, LINEAGE)
    rows = result.candidates
    assert tuple(row.candidate_id for row in rows) == IDS
    assert [row.is_status_quo for row in rows] == [cid == STATUS_QUO_ID for cid in IDS]
    assert [row.changes for row in rows] == [EXPECTED_CHANGES[cid] for cid in IDS]
    assert [row.plateau_score for row in rows] == [SCORES[cid] for cid in IDS]
    assert [(row.paired_lcb, row.cost_multiple, row.lab) for row in rows] == [
        (None if cid == STATUS_QUO_ID else D("0.01"), D("2.0"), PASS_LAB) for cid in IDS
    ]
    assert result.objectives == tuple(J_BY_ID[cid] for cid in IDS)
    assert (result.failures, result.study, result.policy) == ((), STUDY, POLICY)
    assert result.outcomes == tuple(
        TrialOutcome(
            candidate_id=cid,
            is_status_quo=cid == STATUS_QUO_ID,
            verdict=TrialVerdict.ADMITTED,
            reasons=(),
            lab_reasons=(),
        )
        for cid in IDS
    )
    ranked = tuple(cid for cid in RANKING if cid != STATUS_QUO_ID)
    assert len(ranked) == 26
    assert result.proposals == tuple(
        RetuneProposal(
            rank=rank,
            candidate_id=cid,
            plateau_score=SCORED[cid],
            changes=EXPECTED_CHANGES[cid],
        )
        for rank, cid in enumerate(ranked, start=1)
    )
    # Hand-computed anchors: the status quo's closed neighbourhood averages to its own J 0.14;
    # the corner (1, 1, 1) is first with (0.27 + 0.18 + 0.24 + 0.26) / 4 = 19/80.
    assert rows[13].plateau_score == Fraction(7, 50)
    first = result.proposals[0]
    assert (first.rank, first.candidate_id, first.plateau_score) == (1, IDS[26], Fraction(19, 80))
    # The adjacent value: a PBO over 15 candidates is one short of the floor 16; 16 admits.
    short = _reduced(module, study=replace(STUDY, candidate_count=15))
    assert [(outcome.verdict, outcome.reasons) for outcome in short.outcomes] == [
        (TrialVerdict.INSUFFICIENT, (GateReason.PBO_TOO_FEW_CANDIDATES,))
    ] * 27
    assert short.proposals == ()
    assert _reduced(module, study=replace(STUDY, candidate_count=16)).proposals == result.proposals


def a_failure_is_carried_and_its_neighbours_are_unscored(module: ModuleType) -> None:
    """A failure stays a trial with every number None; every score that needs its J is None."""
    failure = _failure(module, FAILED_ID)
    result = _reduced(module, evaluations=_rows(module, {FAILED_ID: failure}))
    assert result.failures == (failure,)
    assert len(result.outcomes) == len(result.candidates) == 27
    unscored = {FAILED_ID, *grid_neighbours(GRID)[FAILED_ID]}
    assert unscored == {IDS[index] for index in (13, 19, 21, 22, 23, 25)}
    expected = plateau_scores(GRID, {**J_BY_ID, FAILED_ID: None})
    assert [row.plateau_score for row in result.candidates] == [expected[cid] for cid in IDS]
    assert {row.candidate_id for row in result.candidates if row.plateau_score is None} == unscored
    failed_row = result.candidates[22]
    assert failed_row.candidate_id == FAILED_ID
    assert (failed_row.paired_lcb, failed_row.cost_multiple, failed_row.lab) == (None, None, None)
    assert failed_row.changes == (ParamChange("a", D(10), D(11)),)
    assert result.objectives[22] is None
    verdicts = {o.candidate_id: (o.verdict, o.reasons) for o in result.outcomes}
    assert verdicts[FAILED_ID] == (
        TrialVerdict.INSUFFICIENT,
        (
            GateReason.MISSING_COST_MULTIPLE,
            GateReason.MISSING_LAB_JUDGEMENT,
            GateReason.MISSING_PAIRED_LCB,
            GateReason.MISSING_PLATEAU_SCORE,
        ),
    )
    for cid in unscored - {FAILED_ID}:
        assert verdicts[cid] == (TrialVerdict.INSUFFICIENT, (GateReason.MISSING_PLATEAU_SCORE,))
    for cid in set(IDS) - unscored:
        assert verdicts[cid] == (TrialVerdict.ADMITTED, ())
    assert tuple(p.candidate_id for p in result.proposals) == plateau_ranking(expected)
    assert len(result.proposals) == 21
    # The adjacent value: an evaluation without J is no failure; only its score is missing.
    no_j = _reduced(module, evaluations=_one(module, FAILED_ID, j=None))
    assert no_j.failures == ()
    assert [row.plateau_score for row in no_j.candidates] == [expected[cid] for cid in IDS]
    assert no_j.outcomes[22].reasons == (GateReason.MISSING_PLATEAU_SCORE,)


def the_result_does_not_depend_on_the_evaluation_order(module: ModuleType) -> None:
    """Any order of the evaluations gives an equal result and the same result id."""
    two_failed = {
        IDS[0]: _failure(module, IDS[0], "TIMEOUT"),
        IDS[26]: _failure(module, IDS[26]),
    }
    forward = _rows(module, two_failed)
    base = _reduced(module, evaluations=forward)
    assert tuple(failure.candidate_id for failure in base.failures) == (IDS[0], IDS[26])
    for order in (forward[::-1], [*forward[13:], *forward[:13]], iter(forward[::-1])):
        again = _reduced(module, evaluations=order)
        assert again == base
        assert again.result_id == base.result_id
    # The adjacent value: the same numbers on other candidates are another result.
    swapped = _rows(
        module,
        {
            **two_failed,
            IDS[1]: _evaluation(module, IDS[1], j=J_BY_ID[IDS[2]]),
            IDS[2]: _evaluation(module, IDS[2], j=J_BY_ID[IDS[1]]),
        },
    )
    assert _reduced(module, evaluations=swapped).result_id != base.result_id


def the_result_id_moves_with_every_number(module: ModuleType) -> None:
    """Each number of the evaluations, the study and the policy changed alone moves the id."""
    base = _reduced(module)
    target = IDS[0]
    variants = (
        base,
        _reduced(module, evaluations=_one(module, target, j=D("0.01000000000000000001"))),
        _reduced(module, evaluations=_one(module, target, j=D("0.02"))),
        _reduced(module, evaluations=_one(module, target, paired_lcb=D("0.02"))),
        _reduced(module, evaluations=_one(module, target, cost_multiple=D(3))),
        _reduced(module, evaluations=_one(module, target, lab=FAIL_LAB)),
        _reduced(module, evaluations=_one(module, target, lab=FAIL_OTHER_LAB)),
        _reduced(module, evaluations=_rows(module, {target: _failure(module, target, "TIMEOUT")})),
        _reduced(module, evaluations=_rows(module, {target: _failure(module, target)})),
        _reduced(module, study=replace(STUDY, pbo=D("0.11"))),
        _reduced(module, study=replace(STUDY, candidate_count=26)),
        _reduced(module, study=replace(STUDY, no_edge=None)),
        _reduced(module, study=replace(STUDY, cost_multiple=D(3))),
        _reduced(module, policy=replace(POLICY, stress_multiple=None)),
        _reduced(module, policy=replace(POLICY, min_pbo_candidates=17)),
        _reduced(module, policy=replace(POLICY, pbo_max=D("0.19"))),
        _reduced(module, policy=replace(POLICY, paired_lcb_above=D("0.001"))),
    )
    assert len({variant.result_id for variant in variants}) == len(variants)
    assert len(set(variants)) == len(variants)
    # Decision 1: a J change below the score quantum moves only the objectives in the payload.
    tiny, written = variants[1].to_payload(), base.to_payload()
    assert tiny["objectives"] != written["objectives"]
    assert {key: tiny[key] for key in tiny if key != "objectives"} == {
        key: written[key] for key in written if key != "objectives"
    }
    # The adjacent value: the same numbers written another way are the same result and id.
    same = _reduced(module, policy=replace(POLICY, stress_multiple=D("2.00")))
    assert same == base
    assert same.result_id == base.result_id


def the_payload_holds_every_field_by_name(module: ModuleType) -> None:
    """Every record of the payload is an object keyed by exactly its field names."""
    failure = _failure(module, FAILED_ID)
    evaluations = _rows(
        module, {FAILED_ID: failure, IDS[0]: _evaluation(module, IDS[0], lab=FAIL_LAB)}
    )
    result = _reduced(module, evaluations=evaluations)
    payload = result.to_payload()
    assert set(payload) == _names(module.RetuneStudyResult)
    assert (payload["study_id"], payload["lineage_id"]) == (PLAN.study_id, LINEAGE)
    assert payload["objectives"] == [None if cid == FAILED_ID else J_BY_ID[cid] for cid in IDS]
    assert payload["failures"] == [{"candidate_id": FAILED_ID, "code": "CPCV_NOT_APPLICABLE"}]
    assert set(payload["failures"][0]) == _names(module.EvaluationFailure)
    assert payload["study"] == {
        "pbo": D("0.10"),
        "candidate_count": 27,
        "no_edge": False,
        "cost_multiple": D("2.0"),
    }
    assert payload["policy"] == {
        "stress_multiple": D("2.0"),
        "min_pbo_candidates": 16,
        "pbo_max": D("0.20"),
        "paired_lcb_above": D("0"),
    }
    assert set(payload["study"]) == _names(StudyNumbers)
    assert set(payload["policy"]) == _names(RetuneGatePolicy)
    rows = payload["candidates"]
    assert [row["candidate_id"] for row in rows] == list(IDS)
    for row in rows:
        assert set(row) == _names(CandidateNumbers)
    changes = [change for row in rows for change in row["changes"]]
    assert len(changes) == 54  # 6 one-axis, 12 two-axis and 8 three-axis candidates
    for change in changes:
        assert set(change) == _names(ParamChange)
    assert rows[0]["changes"][0] == {"after": D(9), "before": D(10), "name": "a"}
    assert rows[0]["lab"] == {"reasons": ["DSR_FAMILY"], "verdict": "FAIL"}
    assert set(rows[0]["lab"]) == _names(LabJudgement)
    assert rows[22]["lab"] is None
    for outcome in payload["outcomes"]:
        assert set(outcome) == _names(TrialOutcome)
    assert payload["outcomes"][0]["lab_reasons"] == ["DSR_FAMILY"]
    for proposal in payload["proposals"]:
        assert set(proposal) == _names(RetuneProposal)
    assert [p["rank"] for p in payload["proposals"]] == list(range(1, 21))
    assert result.result_id == content_id("rtr_", payload)
    assert result.result_id.startswith("rtr_")
    assert len(result.result_id) == 30


def scores_are_written_quantized_and_enums_as_values(module: ModuleType) -> None:
    """A score is written at 1E-12 through quantize_plateau_score; an enum as its plain value."""
    result = _reduced(module, evaluations=_one(module, IDS[0], lab=FAIL_LAB))
    payload = result.to_payload()
    for row in payload["candidates"]:
        written = row["plateau_score"]
        assert type(written) is Decimal
        assert written.as_tuple().exponent == -12
        assert written == quantize_plateau_score(SCORED[row["candidate_id"]])
    for proposal in payload["proposals"]:
        assert type(proposal["plateau_score"]) is Decimal
        assert proposal["plateau_score"] == quantize_plateau_score(SCORED[proposal["candidate_id"]])
        assert proposal["plateau_score"].as_tuple().exponent == -12
    assert str(payload["candidates"][13]["plateau_score"]) == "0.140000000000"
    assert str(payload["proposals"][0]["plateau_score"]) == "0.237500000000"
    for outcome in payload["outcomes"]:
        assert type(outcome["verdict"]) is str
        assert all(type(reason) is str for reason in outcome["reasons"])
    assert payload["outcomes"][0]["verdict"] == "REJECTED"
    assert payload["outcomes"][0]["reasons"] == ["LAB_FAILED"]
    assert type(payload["candidates"][0]["lab"]["verdict"]) is str
    assert payload["candidates"][0]["lab"]["verdict"] == "FAIL"
    # The adjacent value: the exact Fraction itself has no canonical form.
    assert _outcome(partial(content_id, "rtr_", {"plateau_score": Fraction(7, 50)})) == Refused(
        CanonicalJsonError, "type Fraction has no canonical JSON form"
    )


def an_incomplete_foreign_or_repeated_roster_passes_through_unchanged(module: ModuleType) -> None:
    """The roster refusal of require_full_roster reaches the caller unchanged."""
    full = _rows(module)
    assert type(_reduce(module, evaluations=full)) is module.RetuneStudyResult
    stray = retune_grid((_axis("z", "1", "1", "0", "2"),)).candidates[0].candidate_id
    assert stray not in IDS
    stray_row = module.CandidateEvaluation(
        candidate_id=stray, j=D("0.5"), paired_lcb=D("0.01"), cost_multiple=D("2.0"), lab=PASS_LAB
    )
    dropped = [row for row in full if row.candidate_id != IDS[3]]
    cases = (
        (dropped, ((IDS[3],), (), ())),
        ([*full, stray_row], ((), (stray,), ())),
        ([*full, _evaluation(module, IDS[0])], ((), (), (IDS[0],))),
        ([*full, _failure(module, IDS[0], "TIMEOUT")], ((), (), (IDS[0],))),
    )
    for rows, (missing, foreign, duplicates) in cases:
        expected = _roster_refusal(row.candidate_id for row in rows)
        assert expected[:3] == (missing, foreign, duplicates)
        assert _reduce(module, evaluations=rows) == expected


def a_grid_that_is_not_the_plans_is_refused(module: ModuleType) -> None:
    """The grid's ids in grid order are the plan's ids, and its status quo is the plan's."""
    error = module.RetuneStudyError
    not_roster = Refused(error, f"the grid's candidates are not the roster of {PLAN.study_id}")
    assert _reduce(module, grid=retune_grid(AXES[:2])) == not_roster
    backwards = RetuneGrid(axes=GRID.axes, candidates=GRID.candidates[::-1])
    assert _reduce(module, grid=backwards) == not_roster
    # The adjacent value: the same axes given in another order form the plan's grid.
    assert _reduced(module, grid=retune_grid(AXES[::-1])) == _reduced(module)
    low_rows = [
        module.CandidateEvaluation(
            candidate_id=cid, j=D("0.01"), paired_lcb=None, cost_multiple=None, lab=None
        )
        for cid in LOW_PLAN.candidate_ids
    ]
    clipped = {"plan": LOW_PLAN, "evaluations": low_rows, "study": NO_PBO}
    assert _reduce(module, grid=HIGH_GRID, **clipped) == Refused(
        error, f"the grid's status quo is not the status quo of {LOW_PLAN.study_id}"
    )
    assert type(_reduce(module, grid=LOW_GRID, **clipped)) is module.RetuneStudyResult


def a_grid_that_is_not_what_its_axes_form_is_refused(module: ModuleType) -> None:
    """Decision 8: under the plan's ids and status quo, a grid whose offsets or params are not
    the ones retune_grid forms from its axes is refused; a refusal of the rebuild is named."""
    error = module.RetuneStudyError
    not_formed = Refused(error, f"the grid is not the grid its axes form for {PLAN.study_id}")
    up_a, up_c = GRID.candidates[22], GRID.candidates[14]
    assert (up_a.offsets, up_c.offsets) == ((1, 0, 0), (0, 0, 1))
    swapped_cells = list(GRID.candidates)
    swapped_cells[22] = replace(up_a, offsets=up_c.offsets)
    swapped_cells[14] = replace(up_c, offsets=up_a.offsets)
    swapped = RetuneGrid(axes=GRID.axes, candidates=tuple(swapped_cells))
    # The forgery matters: under the same ids its neighbourhoods give other plateau scores.
    assert dict(plateau_scores(swapped, J_BY_ID)) != dict(SCORES)
    assert _reduce(module, grid=swapped) == not_formed
    moved_cells = list(GRID.candidates)
    moved_cells[22] = replace(up_a, params=(("a", D(12)), *up_a.params[1:]))
    moved = RetuneGrid(axes=GRID.axes, candidates=tuple(moved_cells))
    # The forgery matters: under the same id it changes a to 12, not to the grid's 11.
    assert module.candidate_changes(moved)[FAILED_ID] == (ParamChange("a", D(10), D(12)),)
    assert _reduce(module, grid=moved) == not_formed
    # The rebuild's own refusal (four axes; the 27-candidate design holds 3) is named.
    four_axes = RetuneGrid(axes=(*AXES, FOURTH_AXIS), candidates=GRID.candidates)
    assert _reduce(module, plan=PLAN27, grid=four_axes) == Refused(
        error,
        f"the grid's axes form no grid within the design of {PLAN27.study_id}: "
        "a grid has 1 to 3 axes, not 4",
    )
    # The adjacent values: the plan's grid formed from the axes in another order is accepted,
    # and so is the genuine grid under the 27-candidate design.
    assert _reduced(module, grid=retune_grid(AXES[::-1])) == _reduced(module)
    assert type(_reduce(module, plan=PLAN27, grid=GRID)) is module.RetuneStudyResult


def a_policy_at_another_stress_is_refused(module: ModuleType) -> None:
    """The policy's stress multiple, when given, is the design's; None reaches the gate."""
    error = module.RetuneStudyError
    assert _reduce(module, policy=replace(POLICY, stress_multiple=D(3))) == Refused(
        error, "the policy's stress multiple 3 is not the design's 2.0"
    )
    assert _reduce(module, policy=replace(POLICY, stress_multiple=D("2.0001"))) == Refused(
        error, "the policy's stress multiple 2.0001 is not the design's 2.0"
    )
    assert _reduce(module, plan=STRESS3_PLAN) == Refused(
        error, "the policy's stress multiple 2.0 is not the design's 3"
    )
    # The adjacent values: 2 is the design's 2.0, and 3 is the stress-3 design's own.
    assert _reduced(module, policy=replace(POLICY, stress_multiple=D(2))) == _reduced(module)
    stress3 = replace(POLICY, stress_multiple=D(3))
    assert type(_reduce(module, plan=STRESS3_PLAN, policy=stress3)) is module.RetuneStudyResult
    incomplete = _reduced(module, policy=replace(POLICY, stress_multiple=None))
    assert [(outcome.verdict, outcome.reasons) for outcome in incomplete.outcomes] == [
        (TrialVerdict.REJECTED, (GateReason.POLICY_INCOMPLETE,))
    ] * 27


def a_pbo_over_more_candidates_than_the_trials_is_refused(module: ModuleType) -> None:
    """The PBO's candidates are trials of the study: 28 over 27 trials is refused, 27 is not."""
    assert _reduce(module, study=replace(STUDY, candidate_count=28)) == Refused(
        module.RetuneStudyError,
        f"a PBO over 28 candidates exceeds the 27 trials of {PLAN.study_id}",
    )
    at_roster = _reduced(module, study=replace(STUDY, candidate_count=27))
    assert len(at_roster.proposals) == 26


def the_checks_run_in_their_order(module: ModuleType) -> None:
    """Types, then the grid, then the stress, then the PBO count, then the roster."""
    error = module.RetuneStudyError
    other_grid = retune_grid(AXES[:2])
    stress = replace(POLICY, stress_multiple=D(3))
    over = replace(STUDY, candidate_count=28)
    short_roster = _rows(module)[1:]
    assert _reduce(module, grid=other_grid, evaluations=[*_rows(module), "rtc_X"]) == Refused(
        TypeError, "an evaluation must be a CandidateEvaluation or an EvaluationFailure, not str"
    )
    assert _reduce(module, grid=other_grid, policy=stress) == Refused(
        error, f"the grid's candidates are not the roster of {PLAN.study_id}"
    )
    assert _reduce(module, policy=stress, study=over) == Refused(
        error, "the policy's stress multiple 3 is not the design's 2.0"
    )
    assert _reduce(module, study=over, evaluations=short_roster) == Refused(
        error, f"a PBO over 28 candidates exceeds the 27 trials of {PLAN.study_id}"
    )
    # The adjacent value: the short roster alone is the roster refusal.
    assert _reduce(module, evaluations=short_roster) == _roster_refusal(IDS[1:])


def wrong_types_are_refused(module: ModuleType) -> None:
    """Each argument and each evaluation is exactly its class; any iterable of rows is read."""
    assert type(_reduce(module, evaluations=iter(_rows(module)))) is module.RetuneStudyResult
    not_due = RetuneNotDue(reason=RetuneReason.NOT_ENOUGH, slot_start_ns=SLOT_NS)
    for plan in (not_due, object()):
        assert _reduce(module, plan=plan) == Refused(TypeError, "plan must be a RetuneStudyPlan")
    assert _reduce(module, grid=object()) == Refused(TypeError, "grid must be a RetuneGrid")
    numbers = CandidateNumbers(
        candidate_id=IDS[0],
        is_status_quo=False,
        changes=EXPECTED_CHANGES[IDS[0]],
        plateau_score=None,
        paired_lcb=None,
        cost_multiple=None,
        lab=None,
    )
    evaluation = "an evaluation must be a CandidateEvaluation or an EvaluationFailure, not"
    assert _reduce(module, evaluations=_rows(module, {IDS[0]: numbers})) == Refused(
        TypeError, f"{evaluation} CandidateNumbers"
    )
    assert _reduce(module, evaluations=IDS[0]) == Refused(TypeError, f"{evaluation} str")
    assert _reduce(module, study=None) == Refused(
        TypeError, "study must be StudyNumbers, not NoneType"
    )
    assert _reduce(module, policy=None) == Refused(
        TypeError, "policy must be a RetuneGatePolicy, not NoneType"
    )


def the_evaluation_records_check_their_values(module: ModuleType) -> None:
    """Numbers are None or finite Decimals; a code is 1 to 64 characters without outer space."""
    error = module.RetuneStudyError
    evaluation = module.CandidateEvaluation
    assert type(_make(evaluation, **EVALUATION)) is evaluation
    for name in ("j", "paired_lcb", "cost_multiple"):
        for number in (None, D("-0.5"), D(0)):
            assert type(_make(evaluation, **{**EVALUATION, name: number})) is evaluation
        for wrong, kind in ((0.5, "float"), (1, "int"), ("0.5", "str")):
            assert _make(evaluation, **{**EVALUATION, name: wrong}) == Refused(
                TypeError, f"{name} must be a Decimal or None, not {kind}"
            )
        for text in ("NaN", "Infinity", "-Infinity"):
            assert _make(evaluation, **{**EVALUATION, name: D(text)}) == Refused(
                error, f"{name} must be finite"
            )
    assert _make(evaluation, **{**EVALUATION, "lab": "PASS"}) == Refused(
        TypeError, "lab must be a LabJudgement or None, not str"
    )
    assert _make(evaluation, **{**EVALUATION, "candidate_id": 5}) == Refused(
        TypeError, "candidate_id must be a str, not int"
    )
    failure = module.EvaluationFailure
    for code in ("X", "CPCV_NOT_APPLICABLE", "two words", "A" * 64):
        assert type(_make(failure, candidate_id=IDS[0], code=code)) is failure
    blank = Refused(error, "a failure code must be non-empty without outer white space")
    for code in ("", " ", " X", "X ", "\tX"):
        assert _make(failure, candidate_id=IDS[0], code=code) == blank
    assert _make(failure, candidate_id=IDS[0], code="A" * 65) == Refused(
        error, "a failure code has at most 64 characters"
    )
    assert _make(failure, candidate_id=IDS[0], code=7) == Refused(
        TypeError, "code must be a str, not int"
    )
    assert _make(failure, candidate_id=None, code="X") == Refused(
        TypeError, "candidate_id must be a str, not NoneType"
    )


def the_result_checks_itself(module: ModuleType) -> None:
    """A record built by hand obeys the reduction's rules: forged records are refused."""
    error = module.RetuneStudyError
    failure = _failure(module, FAILED_ID)
    result = _reduced(module, evaluations=_rows(module, {FAILED_ID: failure}))
    assert _forge(result) == result
    gate = Refused(
        error, "the outcomes and proposals are not the gate's answer to the recorded inputs"
    )
    assert _forge(result, outcomes=result.outcomes[::-1]) == gate
    assert _forge(result, proposals=result.proposals[1:]) == gate
    admitted = replace(result.outcomes[22], verdict=TrialVerdict.ADMITTED, reasons=())
    assert _forge(result, outcomes=_put(result.outcomes, 22, admitted)) == gate
    assert _forge(result, objectives=result.objectives[:-1]) == Refused(
        error, "the objectives are not aligned with the candidates"
    )
    carries = Refused(error, f"the failed candidate {FAILED_ID!r} carries a number")
    assert _forge(result, objectives=_put(result.objectives, 22, D("0.5"))) == carries
    lcb_row = replace(result.candidates[22], paired_lcb=D("0.01"))
    assert _forge(result, candidates=_put(result.candidates, 22, lcb_row)) == carries
    misplaced = Refused(
        error, "the failures are not candidates of the result, once each, in candidate order"
    )
    assert _forge(result, failures=(_failure(module, "rtc_X", "TIMEOUT"),)) == misplaced
    assert _forge(result, failures=(failure, failure)) == misplaced
    both = _rows(module, {FAILED_ID: failure, IDS[0]: _failure(module, IDS[0])})
    two = _reduced(module, evaluations=both)
    assert _forge(two, failures=two.failures[::-1]) == misplaced
    for name in ("candidates", "objectives", "failures"):
        assert _forge(result, **{name: list(getattr(result, name))}) == Refused(
            TypeError, f"{name} must be a tuple, not list"
        )
    stand_in = module.CandidateEvaluation(
        candidate_id=FAILED_ID, j=None, paired_lcb=None, cost_multiple=None, lab=None
    )
    assert _forge(result, failures=(stand_in,)) == Refused(
        TypeError, "failures must hold EvaluationFailure values, not CandidateEvaluation"
    )
    assert _forge(result, objectives=_put(result.objectives, 0, 0.01)) == Refused(
        TypeError, "an objective must be a Decimal or None, not float"
    )
    assert _forge(result, study_id="rtx_" + PLAN.study_id[4:]) == Refused(
        error, "study_id must be a re-tune study id"
    )
    assert _forge(result, study_id=None) == Refused(
        TypeError, "study_id must be a str, not NoneType"
    )
    assert _forge(result, lineage_id=None) == Refused(
        TypeError, "lineage_id must be a str, not NoneType"
    )


def a_number_without_a_canonical_form_is_refused_when_built(module: ModuleType) -> None:
    """Decision 7: a number outside the canonical JSON bounds is refused when the result is
    built, never at a later read of its id; the largest exponent inside them builds."""
    inside = _reduced(module, evaluations=_one(module, IDS[0], paired_lcb=D("1E+30")))
    assert inside.result_id.startswith("rtr_")
    outside = _reduce(module, evaluations=_one(module, IDS[0], paired_lcb=D("1E+31")))
    assert outside == Refused(CanonicalJsonError, CANONICAL_BOUND)


def the_records_are_frozen(module: ModuleType) -> None:
    """The result, an evaluation and a failure are immutable: assigning a field is refused."""
    records = (
        (_reduced(module), "study_id", "rts_X"),
        (_evaluation(module, IDS[0]), "j", None),
        (_failure(module, IDS[0]), "code", "TIMEOUT"),
    )
    for record, name, value in records:
        outcome = _outcome(partial(setattr, record, name, value))
        assert isinstance(outcome, Refused)
        assert outcome.error is FrozenInstanceError


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    the_changes_are_the_params_that_differ,
    candidate_changes_refuses_a_grid_it_cannot_read,
    the_happy_path_admits_every_candidate_in_priority_order,
    a_failure_is_carried_and_its_neighbours_are_unscored,
    the_result_does_not_depend_on_the_evaluation_order,
    the_result_id_moves_with_every_number,
    the_payload_holds_every_field_by_name,
    scores_are_written_quantized_and_enums_as_values,
    an_incomplete_foreign_or_repeated_roster_passes_through_unchanged,
    a_grid_that_is_not_the_plans_is_refused,
    a_grid_that_is_not_what_its_axes_form_is_refused,
    a_policy_at_another_stress_is_refused,
    a_pbo_over_more_candidates_than_the_trials_is_refused,
    the_checks_run_in_their_order,
    wrong_types_are_refused,
    the_evaluation_records_check_their_values,
    the_result_checks_itself,
    a_number_without_a_canonical_form_is_refused_when_built,
    the_records_are_frozen,
)

_ROSTER_CALL: Final = "    require_full_roster(plan, [row.candidate_id for row in rows])\n"
_TYPES_CALL: Final = "    rows = _checked_rows(plan, grid, evaluations, study, policy)\n"
_GRID_CALL: Final = "    _check_grid(plan, grid)\n"
_STRESS_CALL: Final = "    _check_stress(plan, policy)\n"
_PBO_CALL: Final = "    _check_pbo_count(plan, study)\n"
_CARRIED: Final = "(objective, row.plateau_score, row.paired_lcb, row.cost_multiple, row.lab)"
_GATE_CHECK: Final = "if (self.outcomes, self.proposals) != (answer.outcomes, answer.proposals):"
_FAILURES_ARG: Final = "failures=tuple(row for row in ordered if type(row) is EvaluationFailure),"


def _drop(line: str) -> tuple[str, str]:
    """An anchor that removes one whole line (written with its indentation and newline)."""
    return (line, "")


MODULE_MUTANTS: Final = (
    pytest.param(
        the_changes_are_the_params_that_differ,
        "for name, after in sorted(candidate.params, key=_param_name)",
        "for name, after in candidate.params",
        id="changes-not_name_sorted",
    ),
    pytest.param(
        the_changes_are_the_params_that_differ,
        "ParamChange(name=name, before=before[name], after=after)",
        "ParamChange(name=name, before=after, after=before[name])",
        id="changes-before_after_swapped",
    ),
    pytest.param(
        the_changes_are_the_params_that_differ,
        "if after != before[name]",
        "if after > before[name]",
        id="changes-only_increases",
    ),
    pytest.param(
        the_changes_are_the_params_that_differ,
        "return MappingProxyType(changes)",
        "return changes",
        id="changes-writable_mapping",
    ),
    pytest.param(
        candidate_changes_refuses_a_grid_it_cannot_read,
        "if _param_names(candidate) != names:",
        "if False:",
        id="changes-other_params_read",
    ),
    pytest.param(
        candidate_changes_refuses_a_grid_it_cannot_read,
        "if candidate.candidate_id in changes:",
        "if False:",
        id="changes-repeated_id_overwritten",
    ),
    pytest.param(
        candidate_changes_refuses_a_grid_it_cannot_read,
        '    if type(grid) is not RetuneGrid:\n        raise TypeError("grid must be a RetuneGrid")'
        "\n    status_quo = grid.status_quo",
        '    if grid is None:\n        raise TypeError("grid must be a RetuneGrid")'
        "\n    status_quo = grid.status_quo",
        id="changes-grid_subclass",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "is_status_quo=row.candidate_id == plan.status_quo_id,",
        "is_status_quo=False,",
        id="happy-no_status_quo",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "score=scores[row.candidate_id],",
        "score=scores[plan.status_quo_id],",
        id="happy-score_of_another",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "changes=changes[row.candidate_id],",
        "changes=changes[plan.candidate_ids[0]],",
        id="happy-changes_of_another",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "paired_lcb=row.paired_lcb,",
        "paired_lcb=None,",
        id="happy-lcb_dropped",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "cost_multiple=row.cost_multiple,",
        "cost_multiple=None,",
        id="happy-cost_multiple_dropped",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "lab=row.lab,",
        "lab=None,",
        id="happy-lab_dropped",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "return row.j if type(row) is CandidateEvaluation else None",
        "return None",
        id="happy-j_dropped",
    ),
    pytest.param(
        the_happy_path_admits_every_candidate_in_priority_order,
        "dict(zip(plan.candidate_ids, objectives, strict=True))",
        "dict(zip(plan.candidate_ids[::-1], objectives, strict=True))",
        id="happy-j_misassigned",
    ),
    pytest.param(
        a_failure_is_carried_and_its_neighbours_are_unscored,
        _FAILURES_ARG,
        "failures=(),",
        id="failure-not_carried",
    ),
    pytest.param(
        a_failure_is_carried_and_its_neighbours_are_unscored,
        "paired_lcb=None,",
        "paired_lcb=Decimal(1),",
        id="failure-carries_a_number",
    ),
    pytest.param(
        the_result_does_not_depend_on_the_evaluation_order,
        "ordered = tuple(by_id[candidate_id] for candidate_id in plan.candidate_ids)",
        "ordered = rows",
        id="order-input_order",
    ),
    pytest.param(
        the_result_does_not_depend_on_the_evaluation_order,
        _FAILURES_ARG,
        "failures=tuple(row for row in rows if type(row) is EvaluationFailure),",
        id="order-failures_in_input_order",
    ),
    pytest.param(
        the_result_id_moves_with_every_number,
        *_drop('            "objectives": list(self.objectives),\n'),
        id="moves-objectives",
    ),
    pytest.param(
        the_result_id_moves_with_every_number,
        *_drop('            "study": _fields_payload(self.study),\n'),
        id="moves-study",
    ),
    pytest.param(
        the_result_id_moves_with_every_number,
        *_drop('            "policy": _fields_payload(self.policy),\n'),
        id="moves-policy",
    ),
    pytest.param(
        the_result_id_moves_with_every_number,
        '{"candidate_id": failure.candidate_id, "code": failure.code}',
        '{"candidate_id": failure.candidate_id}',
        id="moves-failure_code",
    ),
    pytest.param(
        the_result_id_moves_with_every_number,
        *_drop('        "paired_lcb": row.paired_lcb,\n'),
        id="moves-paired_lcb",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        *_drop('            "lineage_id": self.lineage_id,\n'),
        id="payload-no_lineage",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        *_drop('            "study_id": self.study_id,\n'),
        id="payload-no_study_id",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        *_drop('        "lab_reasons": list(outcome.lab_reasons),\n'),
        id="payload-no_lab_reasons",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        *_drop('        "rank": proposal.rank,\n'),
        id="payload-no_rank",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        "for field in fields(record)}",
        "for field in fields(record)[1:]}",
        id="payload-field_dropped",
    ),
    pytest.param(
        the_payload_holds_every_field_by_name,
        'RESULT_ID_PREFIX: Final = "rtr_"',
        'RESULT_ID_PREFIX: Final = "rtx_"',
        id="payload-prefix",
    ),
    pytest.param(
        scores_are_written_quantized_and_enums_as_values,
        "return None if score is None else quantize_plateau_score(score)",
        "return score",
        id="written-raw_fraction",
    ),
    pytest.param(
        scores_are_written_quantized_and_enums_as_values,
        "return None if score is None else quantize_plateau_score(score)",
        "return None if score is None else quantize_plateau_score(score).normalize()",
        id="written-not_at_the_quantum",
    ),
    pytest.param(
        scores_are_written_quantized_and_enums_as_values,
        '"verdict": outcome.verdict.value,',
        '"verdict": outcome.verdict,',
        id="written-verdict_enum",
    ),
    pytest.param(
        scores_are_written_quantized_and_enums_as_values,
        '"reasons": [reason.value for reason in outcome.reasons],',
        '"reasons": list(outcome.reasons),',
        id="written-reason_enums",
    ),
    pytest.param(
        scores_are_written_quantized_and_enums_as_values,
        '"verdict": lab.verdict.value}',
        '"verdict": lab.verdict}',
        id="written-lab_verdict_enum",
    ),
    pytest.param(
        an_incomplete_foreign_or_repeated_roster_passes_through_unchanged,
        _ROSTER_CALL,
        "    require_full_roster(plan, list(dict.fromkeys(row.candidate_id for row in rows)))\n",
        id="roster-repeats_dropped",
    ),
    pytest.param(
        an_incomplete_foreign_or_repeated_roster_passes_through_unchanged,
        _ROSTER_CALL,
        "    require_full_roster(plan, plan.candidate_ids)\n",
        id="roster-not_the_evaluated_ids",
    ),
    pytest.param(
        a_grid_that_is_not_the_plans_is_refused,
        "if tuple(candidate.candidate_id for candidate in grid.candidates) != plan.candidate_ids:",
        "if {candidate.candidate_id for candidate in grid.candidates} != set(plan.candidate_ids):",
        id="grid-order_ignored",
    ),
    pytest.param(
        a_grid_that_is_not_the_plans_is_refused,
        "if grid.status_quo.candidate_id != plan.status_quo_id:",
        "if False:",
        id="grid-status_quo_unchecked",
    ),
    pytest.param(
        a_grid_that_is_not_what_its_axes_form_is_refused,
        "    if rebuilt != grid:\n",
        "    if False:\n",
        id="grid-not_rebuilt",
    ),
    pytest.param(
        a_grid_that_is_not_what_its_axes_form_is_refused,
        "max_params=plan.design.max_grid_params, max_candidates=plan.design.max_candidates",
        "max_params=4, max_candidates=81",
        id="grid-default_bounds",
    ),
    pytest.param(
        a_grid_that_is_not_what_its_axes_form_is_refused,
        "    except RetuneGridError as error:\n",
        "    except RetuneStudyError as error:\n",
        id="grid-rebuild_refusal_unnamed",
    ),
    pytest.param(
        a_policy_at_another_stress_is_refused,
        "if multiple is not None and multiple != plan.design.stress_multiple:",
        "if multiple is not None and multiple > plan.design.stress_multiple:",
        id="stress-below_accepted",
    ),
    pytest.param(
        a_policy_at_another_stress_is_refused,
        "if multiple is not None and multiple != plan.design.stress_multiple:",
        "if multiple != plan.design.stress_multiple:",
        id="stress-missing_refused",
    ),
    pytest.param(
        a_pbo_over_more_candidates_than_the_trials_is_refused,
        "if study.candidate_count > plan.trial_count:",
        "if study.candidate_count >= plan.trial_count:",
        id="pbo-roster_size_refused",
    ),
    pytest.param(
        a_pbo_over_more_candidates_than_the_trials_is_refused,
        "if study.candidate_count > plan.trial_count:",
        "if study.candidate_count > plan.trial_count + 1:",
        id="pbo-one_over_accepted",
    ),
    pytest.param(
        the_checks_run_in_their_order,
        _TYPES_CALL + _GRID_CALL,
        _GRID_CALL + _TYPES_CALL,
        id="order-grid_before_types",
    ),
    pytest.param(
        the_checks_run_in_their_order,
        _GRID_CALL + _STRESS_CALL,
        _STRESS_CALL + _GRID_CALL,
        id="order-stress_before_grid",
    ),
    pytest.param(
        the_checks_run_in_their_order,
        _STRESS_CALL + _PBO_CALL,
        _PBO_CALL + _STRESS_CALL,
        id="order-pbo_before_stress",
    ),
    pytest.param(
        the_checks_run_in_their_order,
        _PBO_CALL + _ROSTER_CALL,
        _ROSTER_CALL + _PBO_CALL,
        id="order-roster_before_pbo",
    ),
    pytest.param(
        wrong_types_are_refused,
        "if type(plan) is not RetuneStudyPlan:",
        "if plan is None:",
        id="types-plan",
    ),
    pytest.param(
        wrong_types_are_refused,
        'RetuneStudyPlan")\n    if type(grid) is not RetuneGrid:',
        'RetuneStudyPlan")\n    if grid is None:',
        id="types-grid",
    ),
    pytest.param(
        wrong_types_are_refused,
        "if type(row) is not CandidateEvaluation and type(row) is not EvaluationFailure:",
        "if row is None:",
        id="types-evaluation",
    ),
    pytest.param(
        wrong_types_are_refused,
        "if type(study) is not StudyNumbers:",
        "if study is False:",
        id="types-study",
    ),
    pytest.param(
        wrong_types_are_refused,
        "if type(policy) is not RetuneGatePolicy:",
        "if policy is False:",
        id="types-policy",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        '_optional_number("j", self.j)',
        "None",
        id="records-j_unchecked",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        '_optional_number("paired_lcb", self.paired_lcb)',
        "None",
        id="records-lcb_unchecked",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        '_optional_number("cost_multiple", self.cost_multiple)',
        "None",
        id="records-cost_multiple_unchecked",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if not value.is_finite():",
        "if value.is_nan():",
        id="records-infinity",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if type(value) is not Decimal:",
        "if isinstance(value, float):",
        id="records-int_number",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if self.lab is not None and type(self.lab) is not LabJudgement:",
        "if False:",
        id="records-lab_type",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if type(value) is not str:",
        "if value is None:",
        id="records-id_type",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if not self.code or self.code != self.code.strip():",
        "if self.code != self.code.strip():",
        id="records-empty_code",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if not self.code or self.code != self.code.strip():",
        "if not self.code:",
        id="records-outer_space",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "FAILURE_CODE_MAX: Final = 64",
        "FAILURE_CODE_MAX: Final = 65",
        id="records-code_bound",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if len(self.code) > FAILURE_CODE_MAX:",
        "if len(self.code) >= FAILURE_CODE_MAX:",
        id="records-code_at_bound",
    ),
    pytest.param(
        the_evaluation_records_check_their_values,
        "if type(self.code) is not str:",
        "if self.code is None:",
        id="records-code_type",
    ),
    pytest.param(the_result_checks_itself, _GATE_CHECK, "if False:", id="self-gate_unchecked"),
    pytest.param(
        the_result_checks_itself,
        _GATE_CHECK,
        "if self.outcomes != answer.outcomes:",
        id="self-proposals_unchecked",
    ),
    pytest.param(
        the_result_checks_itself,
        "if len(numbers) != len(rows):",
        "if len(numbers) > len(rows):",
        id="self-short_objectives",
    ),
    pytest.param(
        the_result_checks_itself,
        _CARRIED,
        "(row.plateau_score, row.paired_lcb, row.cost_multiple, row.lab)",
        id="self-failure_objective",
    ),
    pytest.param(
        the_result_checks_itself,
        _CARRIED,
        "(objective, row.plateau_score, row.cost_multiple, row.lab)",
        id="self-failure_lcb",
    ),
    pytest.param(
        the_result_checks_itself,
        "if failed_ids != list(carried):",
        "if set(failed_ids) != set(carried):",
        id="self-failures_as_a_set",
    ),
    pytest.param(
        the_result_checks_itself,
        "if type(value) is not tuple:",
        "if value is None:",
        id="self-lists_accepted",
    ),
    pytest.param(
        the_result_checks_itself,
        "if type(failure) is not EvaluationFailure:",
        "if failure is None:",
        id="self-failure_type",
    ),
    pytest.param(
        the_result_checks_itself,
        '_optional_number("an objective", objective)',
        "None",
        id="self-objective_type",
    ),
    pytest.param(
        the_result_checks_itself,
        "if not study_id.startswith(STUDY_ID_PREFIX):",
        "if not study_id:",
        id="self-study_id_prefix",
    ),
    pytest.param(
        the_result_checks_itself,
        "if type(study_id) is not str:",
        "if study_id is False:",
        id="self-study_id_type",
    ),
    pytest.param(
        the_result_checks_itself,
        "if type(lineage_id) is not str:",
        "if lineage_id is False:",
        id="self-lineage_type",
    ),
    pytest.param(
        the_result_checks_itself,
        "_check_trials(self.candidates, self.objectives, self.failures)",
        "None",
        id="self-trials_unchecked",
    ),
    pytest.param(
        a_number_without_a_canonical_form_is_refused_when_built,
        *_drop("        content_id(RESULT_ID_PREFIX, self.to_payload())\n"),
        id="canonical-unchecked_when_built",
    ),
    pytest.param(
        the_records_are_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)\nclass RetuneStudyResult:",
        "@dataclass(frozen=False, slots=True, kw_only=True)\nclass RetuneStudyResult:",
        id="frozen-result",
    ),
    pytest.param(
        the_records_are_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)\nclass CandidateEvaluation:",
        "@dataclass(frozen=False, slots=True, kw_only=True)\nclass CandidateEvaluation:",
        id="frozen-evaluation",
    ),
    pytest.param(
        the_records_are_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)\nclass EvaluationFailure:",
        "@dataclass(frozen=False, slots=True, kw_only=True)\nclass EvaluationFailure:",
        id="frozen-failure",
    ),
)


# --- text controls: each reads the real source ---------------------------------------------------


def _imports(text: str) -> dict[str, set[str]]:
    """Each imported module of ``text`` and the names taken from it (empty for ``import m``)."""
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set())
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            found.setdefault(node.module or "", set()).update(alias.name for alias in node.names)
    return found


def imports_only_its_suppliers(text: str) -> None:
    """The slice rule: the stdlib, canonical_json's content_id, the plan, grid and gate."""
    imported = _imports(text)
    assert set(imported) == ALLOWED_IMPORTS
    assert imported["trader_domain.canonical_json"] == {"content_id"}
    for name in imported:
        assert not any(word in name for word in FORBIDDEN_IMPORT_WORDS), name


def exact_and_pure(text: str) -> None:
    """No float literal, no true division, no clock, no randomness, no file or OS access."""
    for node in ast.walk(ast.parse(text)):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"open", "eval", "exec", "__import__"}
    assert IMPURE_MODULES.isdisjoint(_imports(text))


def docstring_records_the_decisions(text: str) -> None:
    """The failure rule, the J binding, the order rule, the stress rule and no authority."""
    doc = ast.get_docstring(ast.parse(text))
    assert doc is not None
    flat = " ".join(doc.split())
    assert "A failure stays a trial: it reaches the gate with every number ``None``" in flat
    assert "The record binds the J of every candidate." in flat
    assert "follow the PLAN order whatever order the evaluations came in" in flat
    assert "A policy stress multiple that is not the design's is refused, never judged" in flat
    assert "The grid is authenticated by its own producer." in flat
    assert "A ``RetuneStudyResult`` carries NO authority" in flat


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    imports_only_its_suppliers,
    exact_and_pure,
    docstring_records_the_decisions,
)

_CANONICAL_IMPORT: Final = "from trader_domain.canonical_json import content_id\n"

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_IMPORT,
        _CANONICAL_IMPORT + "from trader_domain import lab_stats\n",
        id="imports-p12_kernel",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _CANONICAL_IMPORT,
        "from trader_domain.canonical_json import canonical_sha256, content_id\n",
        id="imports-more_than_content_id",
    ),
    pytest.param(
        exact_and_pure,
        "FAILURE_CODE_MAX: Final = 64",
        "FAILURE_CODE_MAX: Final = 64.0",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        "    return param[0]\n",
        "    return param[int(0 / 1)]\n",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        "from typing import Final\n",
        "from typing import Final\nimport random\n",
        id="pure-randomness",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "A failure stays a trial:",
        "A failure is dropped:",
        id="doc-failure",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The record binds the J of every candidate.",
        "The record binds the plateau scores only.",
        id="doc-objectives",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "refused, never judged",
        "judged by the gate",
        id="doc-stress",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "The grid is authenticated by its own producer.",
        "The grid is trusted by its ids.",
        id="doc-grid",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "carries NO authority",
        "carries the authority",
        id="doc-authority",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_fixture_is_what_the_controls_assume() -> None:
    assert utc_datetime_from_ns(SLOT_NS) == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(SLOT_NS).weekday() == SUNDAY
    assert utc_datetime_from_ns(EARLIER_RUN_NS) == datetime(2025, 12, 30, 9, tzinfo=UTC)
    assert PLAN.reason is RetuneReason.TRADES
    assert PLAN.trial_count == len(IDS) == len(set(IDS)) == 27
    assert tuple(candidate.candidate_id for candidate in GRID.candidates) == IDS
    assert GRID.candidates[13].offsets == (0, 0, 0)
    assert IDS[13] == STATUS_QUO_ID
    assert GRID.candidates[22].offsets == (1, 0, 0)
    assert GRID.candidates[26].offsets == (1, 1, 1)
    assert set(grid_neighbours(GRID)[FAILED_ID]) == {IDS[i] for i in (13, 19, 21, 23, 25)}
    assert (J_BY_ID[IDS[0]], J_BY_ID[IDS[26]]) == (D("0.01"), D("0.27"))
    assert len(SCORED) == len(SCORES) == 27
    assert SCORES[STATUS_QUO_ID] == Fraction(7, 50)
    assert RANKING[0] == IDS[26]
    assert sum(len(changes) for changes in EXPECTED_CHANGES.values()) == 54
    assert STRESS3_PLAN.candidate_ids == IDS
    assert STRESS3_PLAN.study_id != PLAN.study_id
    assert PLAN27.candidate_ids == IDS
    assert PLAN27.status_quo_id == STATUS_QUO_ID
    assert (PLAN27.design.max_candidates, PLAN27.design.max_grid_params) == (27, 3)
    assert PLAN27.study_id != PLAN.study_id
    assert FOURTH_AXIS.name not in {axis.name for axis in AXES}
    high_ids = tuple(candidate.candidate_id for candidate in HIGH_GRID.candidates)
    assert LOW_PLAN.candidate_ids == high_ids
    assert LOW_PLAN.status_quo_id != HIGH_GRID.status_quo.candidate_id
    assert POLICY.min_pbo_candidates == 16
    assert STUDY.candidate_count == PLAN.trial_count


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_study)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_study)
    mutant = _mutant(monkeypatch, anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutant)


@pytest.mark.parametrize(("control", "anchor", "replacement"), TEXT_MUTANTS)
def test_the_text_control_kills_its_mutant(
    control: TextControl, anchor: str, replacement: str
) -> None:
    control(_source())
    mutated = _replace_once(_source(), anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutated)


def test_every_control_has_a_mutant() -> None:
    assert {row.values[0] for row in MODULE_MUTANTS} == set(MODULE_CONTROLS)
    assert {row.values[0] for row in TEXT_MUTANTS} == set(TEXT_CONTROLS)


_LAST_LINE: Final = "        proposals=answer.proposals,\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_study
    assert copy.RetuneStudyResult is not lab_retune_study.RetuneStudyResult
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_study.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneStudyError", "x")


def test_an_evaluation_of_one_module_is_foreign_to_its_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # reduce_study takes exactly its own module's records: a copy's evaluation is another class.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert type(_reduce(lab_retune_study)) is lab_retune_study.RetuneStudyResult
    assert _reduce(copy, evaluations=_rows(lab_retune_study)) == Refused(
        TypeError,
        "an evaluation must be a CandidateEvaluation or an EvaluationFailure, "
        "not CandidateEvaluation",
    )
