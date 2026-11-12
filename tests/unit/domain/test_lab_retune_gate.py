"""LE12 re-tune admission gate: LE12-only rules, explicit policy values, LAB judgement as DATA.

Every rule is written once as a CONTROL: a function that runs the gate of a given module on
concrete inputs and asserts the actual outputs. Each control runs on the real module, and each
rule has a source mutant (one exact text replacement of the real module) that must turn its
control RED (lesson 81).
"""

import ast
import io
import sys
import tokenize
import types
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from trader_domain import lab_retune_design as design
from trader_domain import lab_retune_gate as gate
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import (
    RetuneAxis,
    plateau_scores,
    quantize_plateau_score,
    retune_grid,
)

D = Decimal
F = Fraction
M = Any  # a module namespace: the real gate or a mutant of it

_SOURCE: Final = Path(gate.__file__).read_text(encoding="utf-8")
_POLICY_FIELDS: Final = ("stress_multiple", "min_pbo_candidates", "pbo_max", "paired_lcb_above")


# ----------------------------------------------------------------------------------------------
# Inputs, built from the module under test so a mutant judges its own classes.


def _policy(m: M, **over: object) -> Any:
    # The plan values written as literals (LE12, P12 4.5 and BT13), never read from the module.
    values: dict[str, object] = {
        "stress_multiple": D("2.0"),
        "min_pbo_candidates": 16,
        "pbo_max": D("0.20"),
        "paired_lcb_above": D("0"),
    }
    values.update(over)
    return m.RetuneGatePolicy(**values)


def _policy_refusal(m: M, **over: object) -> str | None:
    """The ``ValueError`` message of building this policy, or ``None`` when it builds (a control
    cannot use ``pytest.raises``; see ``_study_refusal``)."""
    try:
        _policy(m, **over)
    except ValueError as error:
        return str(error)
    return None


def _study(m: M, **over: object) -> Any:
    values: dict[str, object] = {
        "pbo": D("0.10"),
        "candidate_count": 16,
        "no_edge": False,
        "cost_multiple": D("2.0"),
    }
    values.update(over)
    return m.StudyNumbers(**values)


def _study_refusal(m: M, **over: object) -> str | None:
    """The ``ValueError`` message of building these study inputs, or ``None`` when they build.

    A control cannot use ``pytest.raises``: its failure is pytest's ``Failed``, a
    ``BaseException`` that escapes ``_holds`` instead of counting as a RED control."""
    try:
        _study(m, **over)
    except ValueError as error:
        return str(error)
    return None


def _pass(m: M) -> Any:
    return m.LabJudgement(verdict=m.LabVerdict.PASS, reasons=())


def _change(m: M) -> Any:
    return m.ParamChange(name="atr_mult", before=D("2.0"), after=D("2.5"))


def _cand(m: M, candidate_id: str = "c1", **over: object) -> Any:
    """A candidate that passes every rule; ``over`` replaces single fields."""
    values: dict[str, object] = {
        "candidate_id": candidate_id,
        "is_status_quo": False,
        "changes": (_change(m),),
        "plateau_score": F(1, 25),
        "paired_lcb": D("0.01"),
        "cost_multiple": D("2.0"),
        "lab": _pass(m),
    }
    values.update(over)
    return m.CandidateNumbers(**values)


def _sq(m: M, **over: object) -> Any:
    values: dict[str, object] = {"is_status_quo": True, "changes": (), "paired_lcb": None}
    values.update(over)
    return _cand(m, "sq", **values)


def _rows(m: M) -> list[Any]:
    return [_cand(m, "a"), _cand(m, "b"), _sq(m)]


def _verdicts(result: Any) -> list[tuple[str, str, tuple[str, ...]]]:
    return [(o.candidate_id, str(o.verdict), tuple(map(str, o.reasons))) for o in result.outcomes]


def _one(
    m: M, candidate: Any, study: Any = None, policy: Any = None
) -> tuple[str, tuple[str, ...]]:
    result = m.evaluate_study(
        [candidate], _study(m) if study is None else study, _policy(m) if policy is None else policy
    )
    assert len(result.outcomes) == 1
    outcome = result.outcomes[0]
    assert outcome.candidate_id == candidate.candidate_id
    admitted = str(outcome.verdict) == "ADMITTED" and not candidate.is_status_quo
    assert [p.candidate_id for p in result.proposals] == (
        [candidate.candidate_id] if admitted else []
    )
    return str(outcome.verdict), tuple(map(str, outcome.reasons))


_OK: Final = ("ADMITTED", ())


def _all(result: Any, verdict: str, reasons: tuple[str, ...]) -> None:
    assert [(v, r) for _, v, r in _verdicts(result)] == [(verdict, reasons)] * len(result.outcomes)
    assert result.outcomes
    assert result.proposals == ()


# ----------------------------------------------------------------------------------------------
# Controls: one per rule, each judging concrete inputs and asserting the actual outputs.


def control_baseline_admitted_with_exact_proposal(m: M) -> None:
    result = m.evaluate_study([_cand(m)], _study(m), _policy(m))
    assert result.outcomes == (
        m.TrialOutcome(
            candidate_id="c1",
            is_status_quo=False,
            verdict=m.TrialVerdict.ADMITTED,
            reasons=(),
            lab_reasons=(),
        ),
    )
    assert result.proposals == (
        m.RetuneProposal(rank=1, candidate_id="c1", plateau_score=F(1, 25), changes=(_change(m),)),
    )


def _control_policy_incomplete(field: str) -> Callable[[M], None]:
    def control(m: M) -> None:
        complete = m.evaluate_study(_rows(m), _study(m), _policy(m))
        assert [v for _, v, _ in _verdicts(complete)] == ["ADMITTED"] * 3
        result = m.evaluate_study(_rows(m), _study(m), _policy(m, **{field: None}))
        _all(result, "REJECTED", ("POLICY_INCOMPLETE",))

    control.__name__ = f"control_policy_incomplete_{field}"
    return control


# The bounds of lab.slip.stress_multiple written as literals (lab_retune_design: the P12
# CostPolicy floor Field(ge=2) and the cap 10), never read from the module.
_STRESS_REFUSAL: Final = "stress_multiple must lie in [2, 10]"


def _verdicts_at_stress(m: M, multiple: Decimal) -> list[str]:
    """The verdicts of a candidate and the status quo whose study, rows and policy all use
    ``multiple`` as the stress multiple."""
    rows = [_cand(m, "a", cost_multiple=multiple), _sq(m, cost_multiple=multiple)]
    study = _study(m, cost_multiple=multiple)
    result = m.evaluate_study(rows, study, _policy(m, stress_multiple=multiple))
    return [v for _, v, _ in _verdicts(result)]


def control_policy_stress_multiple_floor_is_two(m: M) -> None:
    for text in ("2", "2.0", "2.0001"):
        assert _verdicts_at_stress(m, D(text)) == ["ADMITTED"] * 2
    # 1 is the P12 mutation M12-25; 1.9999 is the adjacent value below the floor.
    for text in ("1.9999", "1", "0"):
        assert _policy_refusal(m, stress_multiple=D(text)) == _STRESS_REFUSAL


def control_policy_stress_multiple_cap_is_ten(m: M) -> None:
    for text in ("10", "10.000", "9.9999"):
        assert _verdicts_at_stress(m, D(text)) == ["ADMITTED"] * 2
    for text in ("10.0001", "11", "1E+3"):
        assert _policy_refusal(m, stress_multiple=D(text)) == _STRESS_REFUSAL


def control_pbo_at_max_admits_and_just_above_rejects_all(m: M) -> None:
    at_limit = m.evaluate_study(_rows(m), _study(m, pbo=D("0.20")), _policy(m))
    assert [v for _, v, _ in _verdicts(at_limit)] == ["ADMITTED"] * 3
    assert [p.candidate_id for p in at_limit.proposals] == ["a", "b"]
    above = m.evaluate_study(_rows(m), _study(m, pbo=D("0.2001")), _policy(m))
    _all(above, "REJECTED", ("PBO_ABOVE_MAX",))


def control_pbo_missing_is_insufficient_for_all(m: M) -> None:
    _all(
        m.evaluate_study(_rows(m), _study(m, pbo=None), _policy(m)),
        "INSUFFICIENT",
        ("MISSING_PBO",),
    )


def control_study_pbo_below_zero_is_refused(m: M) -> None:
    assert _one(m, _cand(m), _study(m, pbo=D("0"))) == _OK
    for text in ("-1E-28", "-0.5", "-1E+10"):
        assert _study_refusal(m, pbo=D(text)) == "pbo must lie in [0, 1]"


def control_study_pbo_above_one_is_refused(m: M) -> None:
    unit = _policy(m, pbo_max=D("1"))
    assert _one(m, _cand(m), _study(m, pbo=D("1")), unit) == _OK
    assert _one(m, _cand(m), _study(m, pbo=D("1"))) == ("REJECTED", ("PBO_ABOVE_MAX",))
    for text in ("1.0001", "1E+10"):
        assert _study_refusal(m, pbo=D(text)) == "pbo must lie in [0, 1]"


def control_study_cost_multiple_equals_stress_multiple(m: M) -> None:
    for text in ("2.0", "2", "2.000"):
        same = m.evaluate_study(_rows(m), _study(m, cost_multiple=D(text)), _policy(m))
        assert [v for _, v, _ in _verdicts(same)] == ["ADMITTED"] * 3
        assert [p.candidate_id for p in same.proposals] == ["a", "b"]
    for text in ("1.9999", "2.0001", "1", "3"):
        other = m.evaluate_study(_rows(m), _study(m, cost_multiple=D(text)), _policy(m))
        _all(other, "INSUFFICIENT", ("STUDY_COST_MULTIPLE_NOT_STRESS",))
    # The multiple is the supplied policy value, not a constant.
    three = _policy(m, stress_multiple=D("3"))
    rows = [_cand(m, "a", cost_multiple=D("3")), _sq(m, cost_multiple=D("3"))]
    at_three = m.evaluate_study(rows, _study(m, cost_multiple=D("3")), three)
    assert [v for _, v, _ in _verdicts(at_three)] == ["ADMITTED"] * 2
    _all(
        m.evaluate_study(rows, _study(m, cost_multiple=D("2.0")), three),
        "INSUFFICIENT",
        ("STUDY_COST_MULTIPLE_NOT_STRESS",),
    )


def control_study_cost_multiple_missing_is_insufficient_for_all(m: M) -> None:
    _all(
        m.evaluate_study(_rows(m), _study(m, cost_multiple=None), _policy(m)),
        "INSUFFICIENT",
        ("MISSING_STUDY_COST_MULTIPLE",),
    )


def control_pbo_candidate_floor(m: M) -> None:
    assert _one(m, _cand(m), _study(m, candidate_count=16)) == _OK
    assert _one(m, _cand(m), _study(m, candidate_count=15)) == (
        "INSUFFICIENT",
        ("PBO_TOO_FEW_CANDIDATES",),
    )
    # The floor is the supplied policy value, not a constant.
    loose = _policy(m, min_pbo_candidates=4)
    assert _one(m, _cand(m), _study(m, candidate_count=4), loose) == _OK
    assert _one(m, _cand(m), _study(m, candidate_count=3), loose)[0] == "INSUFFICIENT"


def control_study_pbo_needs_a_candidate(m: M) -> None:
    # The P12 PboEstimate.candidate_count is gt=0: a PBO over no candidate is not a PBO.
    one = _policy(m, min_pbo_candidates=1)
    assert _one(m, _cand(m), _study(m, candidate_count=1), one) == _OK
    for text in ("0", "0.10", "1"):
        assert (
            _study_refusal(m, pbo=D(text), candidate_count=0)
            == "a PBO is estimated over at least one candidate"
        )
    # Without a PBO a count of 0 builds and is judged, never admitted.
    assert _one(m, _cand(m), _study(m, pbo=None, candidate_count=0), one) == (
        "INSUFFICIENT",
        ("MISSING_PBO", "PBO_TOO_FEW_CANDIDATES"),
    )


def control_no_edge_missing_is_insufficient_for_all(m: M) -> None:
    result = m.evaluate_study(_rows(m), _study(m, no_edge=None), _policy(m))
    _all(result, "INSUFFICIENT", ("MISSING_NO_EDGE",))


def control_no_edge_admits_nobody(m: M) -> None:
    clear = m.evaluate_study(_rows(m), _study(m, no_edge=False), _policy(m))
    assert [v for _, v, _ in _verdicts(clear)] == ["ADMITTED"] * 3
    _all(m.evaluate_study(_rows(m), _study(m, no_edge=True), _policy(m)), "REJECTED", ("NO_EDGE",))


def control_cost_multiple_equals_stress_multiple(m: M) -> None:
    for text in ("2.0", "2", "2.000"):
        assert _one(m, _cand(m, cost_multiple=D(text))) == _OK
    for text in ("1.9999", "2.0001", "1", "3"):
        assert _one(m, _cand(m, cost_multiple=D(text))) == (
            "INSUFFICIENT",
            ("COST_MULTIPLE_NOT_STRESS",),
        )
    three, study_three = _policy(m, stress_multiple=D("3")), _study(m, cost_multiple=D("3"))
    assert _one(m, _cand(m, cost_multiple=D("3")), study_three, three) == _OK
    assert _one(m, _cand(m, cost_multiple=D("2.0")), study_three, three) == (
        "INSUFFICIENT",
        ("COST_MULTIPLE_NOT_STRESS",),
    )


def control_cost_multiple_missing(m: M) -> None:
    assert _one(m, _cand(m, cost_multiple=None)) == ("INSUFFICIENT", ("MISSING_COST_MULTIPLE",))


def control_lab_judgement_missing(m: M) -> None:
    assert _one(m, _cand(m, lab=None)) == ("INSUFFICIENT", ("MISSING_LAB_JUDGEMENT",))
    assert _one(m, _sq(m, lab=None)) == ("INSUFFICIENT", ("MISSING_LAB_JUDGEMENT",))


def control_lab_fail_rejects(m: M) -> None:
    fail = m.LabJudgement(verdict=m.LabVerdict.FAIL, reasons=("PARAM_UNSTABLE",))
    assert _one(m, _cand(m, lab=fail)) == ("REJECTED", ("LAB_FAILED",))
    assert _one(m, _sq(m, lab=fail)) == ("REJECTED", ("LAB_FAILED",))


def control_lab_insufficient(m: M) -> None:
    thin = m.LabJudgement(verdict=m.LabVerdict.INSUFFICIENT, reasons=("DSR_FAMILY",))
    assert _one(m, _cand(m, lab=thin)) == ("INSUFFICIENT", ("LAB_INSUFFICIENT",))


def control_lab_reasons_carried_verbatim(m: M) -> None:
    codes = ("PARAM_UNSTABLE", "DSR_GLOBAL_LOW", "lab.some-opaque code")
    fail = m.LabJudgement(verdict=m.LabVerdict.FAIL, reasons=codes)
    result = m.evaluate_study([_cand(m, lab=fail), _cand(m, "ok")], _study(m), _policy(m))
    assert [o.lab_reasons for o in result.outcomes] == [codes, ()]
    incomplete = m.evaluate_study([_cand(m, lab=fail)], _study(m), _policy(m, pbo_max=None))
    assert incomplete.outcomes[0].lab_reasons == codes


def control_plateau_score_missing(m: M) -> None:
    assert _one(m, _cand(m, plateau_score=None)) == ("INSUFFICIENT", ("MISSING_PLATEAU_SCORE",))


def control_paired_lcb_strictly_above_policy_value(m: M) -> None:
    assert _one(m, _cand(m, paired_lcb=D("1E-28"))) == _OK
    for text in ("0", "-0.0001"):
        assert _one(m, _cand(m, paired_lcb=D(text))) == ("REJECTED", ("PAIRED_LCB_NOT_ABOVE",))
    floor = _policy(m, paired_lcb_above=D("0.01"))
    assert _one(m, _cand(m, paired_lcb=D("0.0100001")), policy=floor) == _OK
    assert _one(m, _cand(m, paired_lcb=D("0.01")), policy=floor) == (
        "REJECTED",
        ("PAIRED_LCB_NOT_ABOVE",),
    )


def control_paired_lcb_missing(m: M) -> None:
    assert _one(m, _cand(m, paired_lcb=None)) == ("INSUFFICIENT", ("MISSING_PAIRED_LCB",))


def control_status_quo_lcb_not_read(m: M) -> None:
    assert _one(m, _sq(m, paired_lcb=None)) == _OK
    assert _one(m, _sq(m, paired_lcb=D("-5"))) == _OK


def control_missing_wins_and_all_reasons_sorted(m: M) -> None:
    fail = m.LabJudgement(verdict=m.LabVerdict.FAIL, reasons=("X",))
    verdict, reasons = _one(
        m,
        _cand(m, lab=fail, paired_lcb=D("-1"), plateau_score=None),
        _study(m, pbo=D("0.9"), no_edge=True),
    )
    assert verdict == "INSUFFICIENT"
    assert reasons == (
        "LAB_FAILED",
        "MISSING_PLATEAU_SCORE",
        "NO_EDGE",
        "PAIRED_LCB_NOT_ABOVE",
        "PBO_ABOVE_MAX",
    )
    failing = _one(m, _cand(m, lab=fail, paired_lcb=D("-1")), _study(m, no_edge=True))
    assert failing == ("REJECTED", ("LAB_FAILED", "NO_EDGE", "PAIRED_LCB_NOT_ABOVE"))


def control_one_outcome_per_candidate_failures_retained(m: M) -> None:
    fail = m.LabJudgement(verdict=m.LabVerdict.FAIL, reasons=("X",))
    rows = [
        _cand(m, "z-reject", lab=fail),
        _sq(m),
        _cand(m, "m-gap", cost_multiple=None),
        _cand(m, "a-ok"),
    ]
    result = m.evaluate_study(rows, _study(m), _policy(m))
    assert [(o.candidate_id, o.is_status_quo, str(o.verdict)) for o in result.outcomes] == [
        ("z-reject", False, "REJECTED"),
        ("sq", True, "ADMITTED"),
        ("m-gap", False, "INSUFFICIENT"),
        ("a-ok", False, "ADMITTED"),
    ]
    assert [p.candidate_id for p in result.proposals] == ["a-ok"]


def control_proposals_by_plateau_descending_then_id(m: M) -> None:
    rows = [
        _cand(m, "d", plateau_score=F(1, 100)),
        _cand(m, "b", plateau_score=F(3, 100)),
        _cand(m, "c", plateau_score=F(6, 200)),
        _cand(m, "a", plateau_score=F(3, 100)),
        _cand(m, "e", plateau_score=F(9, 100)),
        _cand(m, "f", plateau_score=F(1, 2), lab=None),
        _cand(m, "g", plateau_score=F(-1, 50)),
    ]
    result = m.evaluate_study(rows, _study(m), _policy(m))
    assert [(p.rank, p.candidate_id, p.plateau_score) for p in result.proposals] == [
        (1, "e", F(9, 100)),
        (2, "a", F(3, 100)),
        (3, "b", F(3, 100)),
        (4, "c", F(3, 100)),
        (5, "d", F(1, 100)),
        (6, "g", F(-1, 50)),
    ]
    assert m.evaluate_study(list(reversed(rows)), _study(m), _policy(m)).proposals == (
        result.proposals
    )


def control_ties_broken_by_id_in_any_input_order(m: M) -> None:
    rows = [_cand(m, cid, plateau_score=F(1, 3)) for cid in ("y", "x", "z")]
    result = m.evaluate_study(rows, _study(m), _policy(m))
    assert [(p.rank, p.candidate_id) for p in result.proposals] == [(1, "x"), (2, "y"), (3, "z")]


def control_exact_fractions_below_the_record_quantum(m: M) -> None:
    # Equal at 1E-12 (what quantize_plateau_score writes), different as exact fractions.
    high = F(1, 3) + F(1, 10**15)
    rows = [_cand(m, "a", plateau_score=F(1, 3)), _cand(m, "b", plateau_score=high)]
    assert quantize_plateau_score(F(1, 3)) == quantize_plateau_score(high)
    result = m.evaluate_study(rows, _study(m), _policy(m))
    assert [p.candidate_id for p in result.proposals] == ["b", "a"]


def control_status_quo_never_proposed(m: M) -> None:
    best = _sq(m, plateau_score=F(9))
    result = m.evaluate_study([best, _cand(m, "c1")], _study(m), _policy(m))
    assert str(result.outcomes[0].verdict) == "ADMITTED"
    assert [p.candidate_id for p in result.proposals] == ["c1"]
    alone = m.evaluate_study([best], _study(m), _policy(m))
    assert (len(alone.outcomes), alone.proposals) == (1, ())


_CONTROLS: Final[tuple[Callable[[M], None], ...]] = (
    control_baseline_admitted_with_exact_proposal,
    *(_control_policy_incomplete(field) for field in _POLICY_FIELDS),
    control_policy_stress_multiple_floor_is_two,
    control_policy_stress_multiple_cap_is_ten,
    control_pbo_at_max_admits_and_just_above_rejects_all,
    control_pbo_missing_is_insufficient_for_all,
    control_study_pbo_below_zero_is_refused,
    control_study_pbo_above_one_is_refused,
    control_study_cost_multiple_equals_stress_multiple,
    control_study_cost_multiple_missing_is_insufficient_for_all,
    control_pbo_candidate_floor,
    control_study_pbo_needs_a_candidate,
    control_no_edge_missing_is_insufficient_for_all,
    control_no_edge_admits_nobody,
    control_cost_multiple_equals_stress_multiple,
    control_cost_multiple_missing,
    control_lab_judgement_missing,
    control_lab_fail_rejects,
    control_lab_insufficient,
    control_lab_reasons_carried_verbatim,
    control_plateau_score_missing,
    control_paired_lcb_strictly_above_policy_value,
    control_paired_lcb_missing,
    control_status_quo_lcb_not_read,
    control_missing_wins_and_all_reasons_sorted,
    control_one_outcome_per_candidate_failures_retained,
    control_proposals_by_plateau_descending_then_id,
    control_ties_broken_by_id_in_any_input_order,
    control_exact_fractions_below_the_record_quantum,
    control_status_quo_never_proposed,
)
_BY_NAME: Final = {control.__name__: control for control in _CONTROLS}


@pytest.mark.parametrize("control", _CONTROLS, ids=[c.__name__ for c in _CONTROLS])
def test_every_control_holds_on_the_real_gate(control: Callable[[M], None]) -> None:
    control(gate)


# ----------------------------------------------------------------------------------------------
# Mutants: (control that must turn RED, exact text in the real module, its replacement).

_MUTANTS: Final = (
    ("control_policy_incomplete_stress_multiple", "policy.stress_multiple is None", "False"),
    ("control_policy_incomplete_min_pbo_candidates", "policy.min_pbo_candidates is None", "False"),
    ("control_policy_incomplete_pbo_max", "policy.pbo_max is None", "False"),
    ("control_policy_incomplete_paired_lcb_above", "policy.paired_lcb_above is None", "False"),
    (
        "control_policy_stress_multiple_floor_is_two",
        'MIN_STRESS_MULTIPLE <= _finite("stress_multiple", value) <= MAX_STRESS_MULTIPLE',
        '_finite("stress_multiple", value) <= MAX_STRESS_MULTIPLE',
    ),
    (
        "control_policy_stress_multiple_cap_is_ten",
        'MIN_STRESS_MULTIPLE <= _finite("stress_multiple", value) <= MAX_STRESS_MULTIPLE',
        'MIN_STRESS_MULTIPLE <= _finite("stress_multiple", value)',
    ),
    (
        "control_study_pbo_needs_a_candidate",
        "self.pbo is not None and self.candidate_count < 1",
        "self.pbo is not None and self.candidate_count < 0",
    ),
    (
        "control_pbo_at_max_admits_and_just_above_rejects_all",
        "study.pbo > pbo_max",
        "study.pbo >= pbo_max",
    ),
    (
        "control_pbo_missing_is_insufficient_for_all",
        "reasons.add(GateReason.MISSING_PBO)",
        "pass",
    ),
    (
        "control_study_pbo_below_zero_is_refused",
        'not _ZERO <= _finite("pbo", self.pbo) <= _ONE',
        'not _finite("pbo", self.pbo) <= _ONE',
    ),
    (
        "control_study_pbo_above_one_is_refused",
        'not _ZERO <= _finite("pbo", self.pbo) <= _ONE',
        'not _ZERO <= _finite("pbo", self.pbo)',
    ),
    (
        "control_study_cost_multiple_equals_stress_multiple",
        "study.cost_multiple != stress_multiple",
        "study.cost_multiple > stress_multiple",
    ),
    (
        "control_study_cost_multiple_missing_is_insufficient_for_all",
        "reasons.add(GateReason.MISSING_STUDY_COST_MULTIPLE)",
        "pass",
    ),
    (
        "control_pbo_candidate_floor",
        "study.candidate_count < min_pbo_candidates",
        "study.candidate_count <= min_pbo_candidates",
    ),
    (
        "control_no_edge_missing_is_insufficient_for_all",
        "reasons.add(GateReason.MISSING_NO_EDGE)",
        "pass",
    ),
    ("control_no_edge_admits_nobody", "elif study.no_edge:", "elif False:"),
    (
        "control_cost_multiple_equals_stress_multiple",
        "candidate.cost_multiple != stress_multiple",
        "candidate.cost_multiple > stress_multiple",
    ),
    (
        "control_cost_multiple_missing",
        "reasons.add(GateReason.MISSING_COST_MULTIPLE)",
        "pass",
    ),
    (
        "control_lab_judgement_missing",
        "return {GateReason.MISSING_LAB_JUDGEMENT}",
        "return set()",
    ),
    ("control_lab_fail_rejects", "if lab.verdict is LabVerdict.FAIL:", "if False:"),
    ("control_lab_insufficient", "if lab.verdict is LabVerdict.INSUFFICIENT:", "if False:"),
    (
        "control_lab_reasons_carried_verbatim",
        "lab_reasons=() if row.lab is None else row.lab.reasons",
        "lab_reasons=()",
    ),
    (
        "control_plateau_score_missing",
        "reasons.add(GateReason.MISSING_PLATEAU_SCORE)",
        "pass",
    ),
    (
        "control_paired_lcb_strictly_above_policy_value",
        "candidate.paired_lcb <= paired_lcb_above",
        "candidate.paired_lcb < paired_lcb_above",
    ),
    ("control_paired_lcb_missing", "reasons.add(GateReason.MISSING_PAIRED_LCB)", "pass"),
    ("control_status_quo_lcb_not_read", "if not candidate.is_status_quo:", "if True:"),
    (
        "control_missing_wins_and_all_reasons_sorted",
        "return TrialVerdict.INSUFFICIENT",
        "return TrialVerdict.REJECTED",
    ),
    (
        "control_one_outcome_per_candidate_failures_retained",
        "        outcomes.append(\n",
        "        if verdict is TrialVerdict.ADMITTED: outcomes.append(\n",
    ),
    (
        "control_proposals_by_plateau_descending_then_id",
        "return (-entry[0], entry[1].candidate_id)",
        "return (entry[0], entry[1].candidate_id)",
    ),
    (
        "control_ties_broken_by_id_in_any_input_order",
        "return (-entry[0], entry[1].candidate_id)",
        'return (-entry[0], "")',
    ),
    (
        "control_baseline_admitted_with_exact_proposal",
        "enumerate(sorted(admitted, key=_priority), start=1)",
        "enumerate(sorted(admitted, key=_priority), start=0)",
    ),
    (
        "control_status_quo_never_proposed",
        "if verdict is TrialVerdict.ADMITTED and not row.is_status_quo and score is not None:",
        "if verdict is TrialVerdict.ADMITTED and score is not None:",
    ),
)


def _mutant(old: str, new: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    assert _SOURCE.count(old) == 1, old
    name = "trader_domain._lab_retune_gate_mutant"
    module = types.ModuleType(name)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(_SOURCE.replace(old, new), f"<mutant {name}>", "exec"), module.__dict__)  # noqa: S102
    return module


def _holds(control: Callable[[M], None], module: M) -> bool:
    try:
        control(module)
    except Exception:  # noqa: BLE001  a crash of a mutant is a RED control
        return False
    return True


def test_every_control_has_a_mutant() -> None:
    assert {control for control, _, _ in _MUTANTS} >= set(_BY_NAME) - {
        "control_exact_fractions_below_the_record_quantum"
    }
    assert set(_BY_NAME) >= {control for control, _, _ in _MUTANTS}


@pytest.mark.parametrize(("control", "old", "new"), _MUTANTS, ids=[m[0] for m in _MUTANTS])
def test_each_mutant_turns_its_control_red(
    control: str, old: str, new: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    subject = _BY_NAME[control]
    assert _holds(subject, gate)
    assert not _holds(subject, _mutant(old, new, monkeypatch))


def test_a_quantized_score_mutant_turns_the_exactness_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The mutant accepts the quantized Decimal of a Fraction instead of the Fraction itself.
    mutant = _mutant(
        "if self.plateau_score is not None and type(self.plateau_score) is not Fraction:",
        "if False:",
        monkeypatch,
    )
    original = mutant.CandidateNumbers.__post_init__

    def quantizing(self: Any) -> None:
        if type(self.plateau_score) is Fraction:
            object.__setattr__(self, "plateau_score", quantize_plateau_score(self.plateau_score))
        original(self)

    monkeypatch.setattr(mutant.CandidateNumbers, "__post_init__", quantizing)
    assert _holds(control_exact_fractions_below_the_record_quantum, gate)
    assert not _holds(control_exact_fractions_below_the_record_quantum, mutant)


# ----------------------------------------------------------------------------------------------
# Shape, refusal and isolation.


def test_the_policy_has_no_default_value_and_the_module_no_default_policy() -> None:
    for cls in (gate.RetuneGatePolicy, gate.StudyNumbers, gate.CandidateNumbers, gate.LabJudgement):
        for field in fields(cls):
            assert field.default is field.default_factory, (cls.__name__, field.name)
    assert tuple(f.name for f in fields(gate.RetuneGatePolicy)) == _POLICY_FIELDS
    with pytest.raises(TypeError):
        gate.RetuneGatePolicy()  # type: ignore[call-arg]
    assert not [
        name
        for name, value in vars(gate).items()
        if isinstance(value, gate.RetuneGatePolicy) and not name.startswith("__")
    ]
    assert "RETUNE_GATE_POLICY" not in vars(gate)


def test_the_lab_thresholds_are_not_judged_again_here() -> None:
    names = {f.name for f in fields(gate.CandidateNumbers)}
    assert not names & {"param_stability", "dsr_family", "dsr_global", "j"}
    assert not {f.name for f in fields(gate.RetuneGatePolicy)} & {
        "param_stability_min",
        "dsr_family_min",
        "dsr_global_min",
    }


_STDLIB_IMPORTS: Final = frozenset(
    {"collections.abc", "dataclasses", "decimal", "enum", "fractions", "typing"}
)
_DESIGN_MODULE: Final = "trader_domain.lab_retune_design"
_FORBIDDEN_MODULES: Final = ("lab_stats", "lab_splits", "lab_gate", "learn_")


def _imports(source: str) -> list[tuple[str, tuple[str, ...]]]:
    """(module, imported names) of every import statement of ``source``, at any depth; an
    ``import x`` lists no names. A relative import is refused: it would hide its target."""
    found: list[tuple[str, tuple[str, ...]]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend((alias.name, ()) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, node.module
            assert node.module is not None
            found.append((node.module, tuple(alias.name for alias in node.names)))
    return found


def _project_closure(start: str) -> set[str]:
    """Every ``trader_domain`` module ``start`` imports, directly or through another one, read
    from the source files (``from trader_domain import x`` included when ``x`` is a module)."""
    root = Path(gate.__file__).parent
    seen: set[str] = set()
    todo = [start]
    while todo:
        module = todo.pop()
        if module in seen:
            continue
        seen.add(module)
        relative = module.removeprefix("trader_domain.").replace(".", "/")
        path = root / f"{relative}.py"
        if not path.is_file():
            path = root / relative / "__init__.py"
        for name, names in _imports(path.read_text(encoding="utf-8")):
            if name == "trader_domain":
                todo.extend(f"{name}.{n}" for n in names if (root / f"{n}.py").is_file())
            elif name.startswith("trader_domain."):
                todo.append(name)
    return seen


def test_the_module_imports_only_the_standard_library_and_the_design_bounds() -> None:
    imports = _imports(_SOURCE)
    assert {module for module, _ in imports} == _STDLIB_IMPORTS | {_DESIGN_MODULE}
    assert [names for module, names in imports if module == _DESIGN_MODULE] == [
        ("MAX_STRESS_MULTIPLE", "MIN_STRESS_MULTIPLE")
    ]
    # No code name (docstrings and string literals excluded) reaches a forbidden module, and no
    # dynamic import could reach one by a string.
    tokens = tokenize.generate_tokens(io.StringIO(_SOURCE).readline)
    names = {token.string for token in tokens if token.type == tokenize.NAME}
    for forbidden in _FORBIDDEN_MODULES:
        assert not [name for name in names if forbidden in name], forbidden
    assert not names & {"__import__", "import_module", "exec", "eval"}


def test_no_forbidden_module_is_reached_through_the_design_module() -> None:
    closure = _project_closure("trader_domain.lab_retune_gate")
    # The walk recurses: the design module and a module only the grid imports are reached.
    assert {_DESIGN_MODULE, "trader_domain.lab_retune_grid", "trader_domain.canonical_json"} <= (
        closure
    )
    assert not [m for m in closure for f in _FORBIDDEN_MODULES if f in m.rpartition(".")[2]]


@pytest.mark.parametrize(
    ("text", "accepted"),
    [
        ("1", False),
        ("1.9999", False),
        ("2", True),
        ("2.0", True),
        ("5.5", True),
        ("10", True),
        ("10.000", True),
        ("10.0001", False),
        ("-2", False),
    ],
)
def test_the_stress_bounds_are_those_of_the_study_design(text: str, accepted: bool) -> None:
    def builds(build: Callable[[], object]) -> bool:
        try:
            build()
        except ValueError:  # RetuneDesignError is a ValueError
            return False
        return True

    value = D(text)
    assert builds(lambda: RetuneStudyDesign(stress_multiple=value)) is accepted
    assert builds(lambda: _policy(gate, stress_multiple=value)) is accepted
    # The gate holds the design module's own objects, not a copy of their values.
    assert vars(gate)["MIN_STRESS_MULTIPLE"] is design.MIN_STRESS_MULTIPLE
    assert vars(gate)["MAX_STRESS_MULTIPLE"] is design.MAX_STRESS_MULTIPLE


def test_the_plateau_scores_of_a_real_grid_feed_the_gate() -> None:
    grid = retune_grid([RetuneAxis("atr", D("2.0"), D("0.5"), D("1.0"), D("3.0"))])
    ids = [c.candidate_id for c in grid.candidates]
    scores = plateau_scores(grid, dict(zip(ids, (D("0.01"), D("0.04"), D("0.10")), strict=True)))
    rows = []
    for candidate in grid.candidates:
        ((name, value),) = candidate.params
        changes = () if candidate.is_status_quo else (gate.ParamChange(name, D("2.0"), value),)
        rows.append(
            _cand(
                gate,
                candidate.candidate_id,
                is_status_quo=candidate.is_status_quo,
                changes=changes,
                plateau_score=scores[candidate.candidate_id],
                paired_lcb=None if candidate.is_status_quo else D("0.01"),
            )
        )
    result = gate.evaluate_study(rows, _study(gate), _policy(gate))
    assert [p.plateau_score for p in result.proposals] == [F(7, 100), F(1, 40)]
    assert [p.candidate_id for p in result.proposals] == [ids[2], ids[0]]
    with pytest.raises(TypeError, match=r"exact Fraction of plateau_scores"):
        replace(rows[0], plateau_score=quantize_plateau_score(F(1, 40)))


@pytest.mark.parametrize(
    ("field", "value", "error", "pattern"),
    [
        ("stress_multiple", D("1.9999"), ValueError, r"^stress_multiple must lie in \[2, 10\]$"),
        ("stress_multiple", D("10.0001"), ValueError, r"^stress_multiple must lie in \[2, 10\]$"),
        ("stress_multiple", D("NaN"), ValueError, r"must be finite"),
        ("stress_multiple", D("Infinity"), ValueError, r"must be finite"),
        ("stress_multiple", 2, TypeError, r"must be a Decimal"),
        ("min_pbo_candidates", 0, ValueError, r"at least 1"),
        ("min_pbo_candidates", True, TypeError, r"must be an int"),
        ("pbo_max", D("1.01"), ValueError, r"must lie in \[0, 1\]"),
        ("pbo_max", D("-0.01"), ValueError, r"must lie in \[0, 1\]"),
        ("paired_lcb_above", D("-1E-28"), ValueError, r"must not be negative"),
        ("paired_lcb_above", 0.0, TypeError, r"must be a Decimal"),
    ],
)
def test_a_malformed_policy_value_is_refused(
    field: str, value: object, error: type[Exception], pattern: str
) -> None:
    assert _policy(gate, **{field: None}) is not None
    with pytest.raises(error, match=pattern):
        _policy(gate, **{field: value})


def test_a_malformed_lab_judgement_is_refused() -> None:
    lab = gate.LabJudgement
    assert lab(verdict=gate.LabVerdict.FAIL, reasons=("A",)).reasons == ("A",)
    with pytest.raises(ValueError, match=r"PASS carries no reason code"):
        lab(verdict=gate.LabVerdict.PASS, reasons=("A",))
    with pytest.raises(ValueError, match=r"PASS carries no reason code"):
        lab(verdict=gate.LabVerdict.FAIL, reasons=())
    with pytest.raises(ValueError, match=r"named more than once"):
        lab(verdict=gate.LabVerdict.FAIL, reasons=("A", "A"))
    with pytest.raises(ValueError, match=r"non-empty"):
        lab(verdict=gate.LabVerdict.FAIL, reasons=(" A",))
    with pytest.raises(TypeError, match=r"must be a str"):
        lab(verdict=gate.LabVerdict.FAIL, reasons=(1,))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"must be a tuple"):
        lab(verdict=gate.LabVerdict.FAIL, reasons=["A"])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"must be a LabVerdict"):
        lab(verdict="PASS", reasons=())  # type: ignore[arg-type]


def test_malformed_candidates_and_studies_are_refused_not_judged() -> None:
    with pytest.raises(TypeError, match=r"exact Fraction"):
        _cand(gate, plateau_score=D("0.04"))
    with pytest.raises(TypeError, match=r"must be a LabJudgement"):
        _cand(gate, lab="PASS")
    with pytest.raises(ValueError, match=r"must be finite"):
        _cand(gate, paired_lcb=D("NaN"))
    with pytest.raises(TypeError, match=r"must be a Decimal"):
        _cand(gate, cost_multiple=2.0)
    with pytest.raises(ValueError, match=r"must be finite"):
        _study(gate, pbo=D("Infinity"))
    with pytest.raises(TypeError, match=r"must be a Decimal"):
        _study(gate, pbo=0.1)
    for text in ("-1E-28", "1.0001"):
        with pytest.raises(ValueError, match=r"^pbo must lie in \[0, 1\]$"):
            _study(gate, pbo=D(text))
    assert [_study(gate, pbo=D(text)).pbo for text in ("0", "1")] == [D(0), D(1)]
    with pytest.raises(ValueError, match=r"must be finite"):
        _study(gate, cost_multiple=D("NaN"))
    with pytest.raises(TypeError, match=r"must be a Decimal"):
        _study(gate, cost_multiple=2)
    with pytest.raises(TypeError, match=r"must be a bool or None"):
        _study(gate, no_edge=1)
    with pytest.raises(TypeError, match=r"must be an int"):
        _study(gate, candidate_count=True)
    with pytest.raises(ValueError, match=r"must not be negative"):
        _study(gate, candidate_count=-1)
    with pytest.raises(ValueError, match=r"must change the value"):
        gate.ParamChange(name="x", before=D("1.0"), after=D("1"))
    with pytest.raises(ValueError, match=r"changed more than once"):
        _cand(gate, changes=(_change(gate), _change(gate)))
    with pytest.raises(ValueError, match=r"status quo changes nothing"):
        _cand(gate, is_status_quo=True)
    with pytest.raises(ValueError, match=r"must change a parameter"):
        _cand(gate, changes=())
    with pytest.raises(ValueError, match=r"non-empty"):
        _cand(gate, candidate_id="")
    with pytest.raises(TypeError, match=r"policy must be RetuneGatePolicy"):
        gate.evaluate_study([_cand(gate)], _study(gate), None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"study must be StudyNumbers"):
        gate.evaluate_study([_cand(gate)], None, _policy(gate))  # type: ignore[arg-type]


def test_duplicate_ids_and_a_second_status_quo_are_refused() -> None:
    policy, study = _policy(gate), _study(gate)
    assert (
        len(gate.evaluate_study([_cand(gate, "a"), _cand(gate, "b")], study, policy).outcomes) == 2
    )
    with pytest.raises(ValueError, match=r"duplicate candidate id: a"):
        gate.evaluate_study([_cand(gate, "a"), _cand(gate, "b"), _cand(gate, "a")], study, policy)
    second = replace(_sq(gate), candidate_id="sq2")
    with pytest.raises(ValueError, match=r"more than one status quo"):
        gate.evaluate_study([_sq(gate), second], study, policy)
    empty = gate.evaluate_study([], study, policy)
    assert (empty.outcomes, empty.proposals) == ((), ())


def test_the_result_is_frozen_data_without_any_authority_field() -> None:
    result = gate.evaluate_study([_cand(gate)], _study(gate), _policy(gate))
    with pytest.raises(FrozenInstanceError):
        result.proposals = ()  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.outcomes[0].verdict = gate.TrialVerdict.REJECTED  # type: ignore[misc]
    assert type(result).__slots__ == ("outcomes", "proposals")
    assert type(result.proposals[0]).__slots__ == (
        "rank",
        "candidate_id",
        "plateau_score",
        "changes",
    )
    assert type(result.outcomes[0]).__slots__ == (
        "candidate_id",
        "is_status_quo",
        "verdict",
        "reasons",
        "lab_reasons",
    )
