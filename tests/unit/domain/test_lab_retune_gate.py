"""LE12 re-tune admission gate: thresholds, one outcome per trial, ordered proposals (DATA only)."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from typing import Final

import pytest

from trader_domain.lab_retune_gate import (
    RETUNE_GATE_POLICY,
    CandidateNumbers,
    GateReason,
    ParamChange,
    PboStatus,
    RetuneGatePolicy,
    RetuneProposal,
    StudyNumbers,
    TrialOutcome,
    TrialVerdict,
    evaluate_study,
)

D = Decimal

# The plan values written as literals (LE12, P12 4.5, BT13), not read from the module constant.
_POLICY: Final = RetuneGatePolicy(
    param_stability_min=D("0.6"),
    dsr_family_min=D("0.95"),
    dsr_global_min=D("0.50"),
    pbo_max=D("0.20"),
    stress_multiple=D("2.0"),
    min_pbo_candidates=16,
)
_STUDY: Final = StudyNumbers(pbo=D("0.10"), pbo_status=PboStatus.ESTIMATE, candidate_count=16)
_CHANGE: Final = ParamChange(name="atr_mult", before=D("2.0"), after=D("2.5"))


def _cand(candidate_id: str = "c1", **over: object) -> CandidateNumbers:
    """A candidate that passes every rule; ``over`` replaces single fields."""
    base = CandidateNumbers(
        candidate_id=candidate_id,
        is_status_quo=False,
        changes=(_CHANGE,),
        j=D("0.05"),
        plateau_score=D("0.04"),
        param_stability=D("0.8"),
        paired_lcb=D("0.01"),
        dsr_family=D("0.97"),
        dsr_global=D("0.60"),
        cost_multiple=D("2.0"),
    )
    return replace(base, **over)  # type: ignore[arg-type]


def _status_quo(**over: object) -> CandidateNumbers:
    return _cand("sq", is_status_quo=True, changes=(), paired_lcb=None, **over)


def _one(candidate: CandidateNumbers, study: StudyNumbers = _STUDY) -> TrialOutcome:
    result = evaluate_study([candidate], study, _POLICY)
    assert len(result.outcomes) == 1
    outcome = result.outcomes[0]
    assert outcome.candidate_id == candidate.candidate_id
    admitted = outcome.verdict is TrialVerdict.ADMITTED and not candidate.is_status_quo
    assert [p.candidate_id for p in result.proposals] == (
        [candidate.candidate_id] if admitted else []
    )
    return outcome


def test_the_policy_constant_is_the_plan_values() -> None:
    assert RETUNE_GATE_POLICY == _POLICY
    assert RETUNE_GATE_POLICY.param_stability_min == D("0.6")
    assert RETUNE_GATE_POLICY.dsr_family_min == D("0.95")
    assert RETUNE_GATE_POLICY.dsr_global_min == D("0.50")
    assert RETUNE_GATE_POLICY.pbo_max == D("0.20")
    assert RETUNE_GATE_POLICY.stress_multiple == D("2.0")
    assert RETUNE_GATE_POLICY.min_pbo_candidates == 16
    assert replace(_POLICY, pbo_max=D("0.21")) != RETUNE_GATE_POLICY
    with pytest.raises(FrozenInstanceError):
        RETUNE_GATE_POLICY.pbo_max = D("0.5")  # type: ignore[misc]


def test_a_fully_passing_candidate_is_admitted_and_proposed_with_exact_values() -> None:
    result = evaluate_study([_cand()], _STUDY, _POLICY)
    assert result.outcomes == (
        TrialOutcome(
            candidate_id="c1", is_status_quo=False, verdict=TrialVerdict.ADMITTED, reasons=()
        ),
    )
    assert result.proposals == (
        RetuneProposal(rank=1, candidate_id="c1", plateau_score=D("0.04"), changes=(_CHANGE,)),
    )


@pytest.mark.parametrize(
    ("field", "passing", "failing", "reason"),
    [
        ("param_stability", "0.6", "0.5999", GateReason.PARAM_STABILITY_BELOW_MIN),
        ("dsr_family", "0.95", "0.9499", GateReason.DSR_FAMILY_BELOW_MIN),
        ("dsr_global", "0.50", "0.4999", GateReason.DSR_GLOBAL_BELOW_MIN),
        ("paired_lcb", "1E-28", "0", GateReason.PAIRED_LCB_NOT_POSITIVE),
        ("paired_lcb", "0.0001", "-0.0001", GateReason.PAIRED_LCB_NOT_POSITIVE),
    ],
)
def test_each_candidate_threshold_at_its_boundary_and_the_adjacent_failing_value(
    field: str, passing: str, failing: str, reason: GateReason
) -> None:
    good = _one(_cand("c1", **{field: D(passing)}))
    assert (good.verdict, good.reasons) == (TrialVerdict.ADMITTED, ())
    bad = _one(_cand("c1", **{field: D(failing)}))
    assert (bad.verdict, bad.reasons) == (TrialVerdict.REJECTED, (reason,))


def test_pbo_at_the_limit_admits_and_just_above_rejects_every_candidate() -> None:
    rows = [_cand("a"), _cand("b"), _status_quo()]
    at_limit = evaluate_study(
        rows,
        StudyNumbers(pbo=D("0.20"), pbo_status=PboStatus.ESTIMATE, candidate_count=16),
        _POLICY,
    )
    assert [o.verdict for o in at_limit.outcomes] == [TrialVerdict.ADMITTED] * 3
    assert [p.candidate_id for p in at_limit.proposals] == ["a", "b"]
    above = evaluate_study(
        rows,
        StudyNumbers(pbo=D("0.2001"), pbo_status=PboStatus.ESTIMATE, candidate_count=16),
        _POLICY,
    )
    assert [(o.verdict, o.reasons) for o in above.outcomes] == [
        (TrialVerdict.REJECTED, (GateReason.PBO_ABOVE_MAX,))
    ] * 3
    assert above.proposals == ()


def test_a_missing_pbo_admits_nobody_and_is_insufficient() -> None:
    rows = [_cand("a"), _cand("b"), _status_quo()]
    result = evaluate_study(
        rows, StudyNumbers(pbo=None, pbo_status=PboStatus.ESTIMATE, candidate_count=16), _POLICY
    )
    assert [(o.verdict, o.reasons) for o in result.outcomes] == [
        (TrialVerdict.INSUFFICIENT, (GateReason.MISSING_PBO,))
    ] * 3
    assert result.proposals == ()


def test_a_pbo_over_too_few_candidates_is_insufficient_and_sixteen_is_enough() -> None:
    enough = _one(
        _cand(), StudyNumbers(pbo=D("0.10"), pbo_status=PboStatus.ESTIMATE, candidate_count=16)
    )
    assert enough.verdict is TrialVerdict.ADMITTED
    few = _one(
        _cand(), StudyNumbers(pbo=D("0.10"), pbo_status=PboStatus.ESTIMATE, candidate_count=15)
    )
    assert (few.verdict, few.reasons) == (
        TrialVerdict.INSUFFICIENT,
        (GateReason.PBO_TOO_FEW_CANDIDATES,),
    )


@pytest.mark.parametrize(
    ("multiple", "verdict", "reasons"),
    [
        ("2.0", TrialVerdict.ADMITTED, ()),
        ("2", TrialVerdict.ADMITTED, ()),
        ("1.0", TrialVerdict.INSUFFICIENT, (GateReason.COST_MULTIPLE_NOT_STRESS,)),
        ("1.9999", TrialVerdict.INSUFFICIENT, (GateReason.COST_MULTIPLE_NOT_STRESS,)),
        ("2.0001", TrialVerdict.INSUFFICIENT, (GateReason.COST_MULTIPLE_NOT_STRESS,)),
        ("3.0", TrialVerdict.INSUFFICIENT, (GateReason.COST_MULTIPLE_NOT_STRESS,)),
    ],
)
def test_numbers_not_computed_at_the_stress_multiple_are_insufficient(
    multiple: str, verdict: TrialVerdict, reasons: tuple[GateReason, ...]
) -> None:
    outcome = _one(_cand(cost_multiple=D(multiple)))
    assert (outcome.verdict, outcome.reasons) == (verdict, reasons)


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("j", GateReason.MISSING_J),
        ("plateau_score", GateReason.MISSING_PLATEAU_SCORE),
        ("param_stability", GateReason.MISSING_PARAM_STABILITY),
        ("paired_lcb", GateReason.MISSING_PAIRED_LCB),
        ("dsr_family", GateReason.MISSING_DSR_FAMILY),
        ("dsr_global", GateReason.MISSING_DSR_GLOBAL),
        ("cost_multiple", GateReason.MISSING_COST_MULTIPLE),
    ],
)
def test_each_missing_number_is_insufficient_and_proposes_nothing(
    field: str, reason: GateReason
) -> None:
    result = evaluate_study([_cand("gap", **{field: None}), _cand("ok")], _STUDY, _POLICY)
    assert [(o.candidate_id, o.verdict, o.reasons) for o in result.outcomes] == [
        ("gap", TrialVerdict.INSUFFICIENT, (reason,)),
        ("ok", TrialVerdict.ADMITTED, ()),
    ]
    assert [p.candidate_id for p in result.proposals] == ["ok"]


def test_all_reasons_are_reported_sorted_and_missing_wins_over_failing() -> None:
    outcome = _one(
        _cand(param_stability=D("0.1"), dsr_family=None, paired_lcb=D("-1"), dsr_global=D("0.1")),
        StudyNumbers(pbo=D("0.9"), pbo_status=PboStatus.ESTIMATE, candidate_count=16),
    )
    assert outcome.verdict is TrialVerdict.INSUFFICIENT
    assert outcome.reasons == (
        GateReason.DSR_GLOBAL_BELOW_MIN,
        GateReason.MISSING_DSR_FAMILY,
        GateReason.PAIRED_LCB_NOT_POSITIVE,
        GateReason.PARAM_STABILITY_BELOW_MIN,
        GateReason.PBO_ABOVE_MAX,
    )
    assert list(outcome.reasons) == sorted(outcome.reasons)


def test_one_outcome_per_candidate_in_input_order_failures_included() -> None:
    rows = [
        _cand("z-reject", dsr_family=D("0.5")),
        _status_quo(),
        _cand("m-gap", j=None),
        _cand("a-ok"),
    ]
    result = evaluate_study(rows, _STUDY, _POLICY)
    assert [(o.candidate_id, o.is_status_quo, o.verdict) for o in result.outcomes] == [
        ("z-reject", False, TrialVerdict.REJECTED),
        ("sq", True, TrialVerdict.ADMITTED),
        ("m-gap", False, TrialVerdict.INSUFFICIENT),
        ("a-ok", False, TrialVerdict.ADMITTED),
    ]
    assert [p.candidate_id for p in result.proposals] == ["a-ok"]


def test_proposals_are_ordered_by_plateau_score_descending_then_id() -> None:
    rows = [
        _cand("d", plateau_score=D("0.01")),
        _cand("b", plateau_score=D("0.03")),
        _cand("c", plateau_score=D("0.030")),
        _cand("a", plateau_score=D("0.03")),
        _cand("e", plateau_score=D("0.09")),
        _cand("f", plateau_score=D("0.50"), param_stability=D("0.1")),
        _cand("g", plateau_score=D("-0.02")),
    ]
    result = evaluate_study(rows, _STUDY, _POLICY)
    assert [(p.rank, p.candidate_id, p.plateau_score) for p in result.proposals] == [
        (1, "e", D("0.09")),
        (2, "a", D("0.03")),
        (3, "b", D("0.03")),
        (4, "c", D("0.030")),
        (5, "d", D("0.01")),
        (6, "g", D("-0.02")),
    ]
    assert str(result.proposals[3].plateau_score) == "0.030"
    reordered = evaluate_study(list(reversed(rows)), _STUDY, _POLICY)
    assert reordered.proposals == result.proposals


def test_the_status_quo_gets_an_outcome_and_never_a_proposal() -> None:
    best = _status_quo(plateau_score=D("9"))
    result = evaluate_study([best, _cand("c1")], _STUDY, _POLICY)
    assert result.outcomes[0] == TrialOutcome(
        candidate_id="sq", is_status_quo=True, verdict=TrialVerdict.ADMITTED, reasons=()
    )
    assert [p.candidate_id for p in result.proposals] == ["c1"]
    alone = evaluate_study([best], _STUDY, _POLICY)
    assert len(alone.outcomes) == 1
    assert alone.proposals == ()
    failing = _one(_status_quo(dsr_family=D("0.1")))
    assert (failing.verdict, failing.reasons) == (
        TrialVerdict.REJECTED,
        (GateReason.DSR_FAMILY_BELOW_MIN,),
    )


def test_proposals_carry_the_exact_before_and_after_values() -> None:
    changes = (
        ParamChange(name="atr_mult", before=D("2.50"), after=D("3.00")),
        ParamChange(name="lookback", before=D("20"), after=D("19")),
    )
    result = evaluate_study([_cand("c1", changes=changes)], _STUDY, _POLICY)
    (proposal,) = result.proposals
    assert proposal.changes == changes
    assert [(c.name, str(c.before), str(c.after)) for c in proposal.changes] == [
        ("atr_mult", "2.50", "3.00"),
        ("lookback", "20", "19"),
    ]


def test_duplicate_candidate_ids_and_a_second_status_quo_are_refused() -> None:
    assert len(evaluate_study([_cand("a"), _cand("b")], _STUDY, _POLICY).outcomes) == 2
    with pytest.raises(ValueError, match=r"duplicate candidate id: a"):
        evaluate_study([_cand("a"), _cand("b"), _cand("a", j=None)], _STUDY, _POLICY)
    second = replace(_status_quo(), candidate_id="sq2")
    with pytest.raises(ValueError, match=r"more than one status quo"):
        evaluate_study([_status_quo(), second], _STUDY, _POLICY)


def test_an_empty_study_has_no_outcome_and_no_proposal() -> None:
    result = evaluate_study([], _STUDY, _POLICY)
    assert (result.outcomes, result.proposals) == ((), ())


def test_malformed_input_is_refused_not_judged() -> None:
    with pytest.raises(ValueError, match=r"must be finite"):
        _cand(dsr_family=D("NaN"))
    with pytest.raises(ValueError, match=r"must be finite"):
        StudyNumbers(pbo=D("Infinity"), pbo_status=PboStatus.ESTIMATE, candidate_count=16)
    with pytest.raises(TypeError, match=r"must be a Decimal"):
        _cand(param_stability=0.7)
    with pytest.raises(TypeError, match=r"must be an int"):
        StudyNumbers(pbo=D("0.1"), pbo_status=PboStatus.ESTIMATE, candidate_count=True)
    with pytest.raises(ValueError, match=r"must not be negative"):
        StudyNumbers(pbo=D("0.1"), pbo_status=PboStatus.ESTIMATE, candidate_count=-1)
    with pytest.raises(ValueError, match=r"must change the value"):
        ParamChange(name="x", before=D("1.0"), after=D("1"))
    with pytest.raises(ValueError, match=r"changed more than once"):
        _cand(changes=(_CHANGE, _CHANGE))
    with pytest.raises(ValueError, match=r"status quo changes nothing"):
        _cand(is_status_quo=True)
    with pytest.raises(ValueError, match=r"must change a parameter"):
        _cand(changes=())
    with pytest.raises(ValueError, match=r"non-empty"):
        _cand(candidate_id="")
    with pytest.raises(ValueError, match=r"must lie in \[0, 1\]"):
        replace(_POLICY, pbo_max=D("1.01"))
    with pytest.raises(ValueError, match=r"at least 1"):
        replace(_POLICY, stress_multiple=D("0.5"))
    with pytest.raises(TypeError, match=r"policy must be RetuneGatePolicy"):
        evaluate_study([_cand()], _STUDY, None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"study must be StudyNumbers"):
        evaluate_study([_cand()], None, _POLICY)  # type: ignore[arg-type]


def test_the_thresholds_come_from_the_supplied_policy_not_from_constants() -> None:
    loose = replace(
        _POLICY,
        param_stability_min=D("0.5"),
        dsr_family_min=D("0.90"),
        dsr_global_min=D("0.40"),
        pbo_max=D("0.30"),
        stress_multiple=D("3"),
        min_pbo_candidates=4,
    )
    row = _cand(
        param_stability=D("0.5"),
        dsr_family=D("0.90"),
        dsr_global=D("0.40"),
        cost_multiple=D("3"),
    )
    study = StudyNumbers(pbo=D("0.30"), pbo_status=PboStatus.ESTIMATE, candidate_count=4)
    assert evaluate_study([row], study, loose).outcomes[0].verdict is TrialVerdict.ADMITTED
    strict = evaluate_study([row], study, _POLICY).outcomes[0]
    assert strict.verdict is TrialVerdict.INSUFFICIENT
    assert strict.reasons == (
        GateReason.COST_MULTIPLE_NOT_STRESS,
        GateReason.DSR_FAMILY_BELOW_MIN,
        GateReason.DSR_GLOBAL_BELOW_MIN,
        GateReason.PARAM_STABILITY_BELOW_MIN,
        GateReason.PBO_ABOVE_MAX,
        GateReason.PBO_TOO_FEW_CANDIDATES,
    )


def test_the_result_is_frozen_data_without_any_authority_field() -> None:
    result = evaluate_study([_cand()], _STUDY, _POLICY)
    with pytest.raises(FrozenInstanceError):
        result.proposals = ()  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.outcomes[0].verdict = TrialVerdict.REJECTED  # type: ignore[misc]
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
    )


def test_a_no_edge_study_admits_nobody_whatever_its_probability() -> None:
    rows = [_cand("a"), _cand("b"), _status_quo()]
    estimate = evaluate_study(rows, _STUDY, _POLICY)
    assert [p.candidate_id for p in estimate.proposals] == ["a", "b"]
    no_edge = StudyNumbers(pbo=D("0.10"), pbo_status=PboStatus.NO_EDGE, candidate_count=16)
    result = evaluate_study(rows, no_edge, _POLICY)
    assert [(o.candidate_id, o.verdict, o.reasons) for o in result.outcomes] == [
        ("a", TrialVerdict.REJECTED, (GateReason.PBO_NO_EDGE,)),
        ("b", TrialVerdict.REJECTED, (GateReason.PBO_NO_EDGE,)),
        ("sq", TrialVerdict.REJECTED, (GateReason.PBO_NO_EDGE,)),
    ]
    assert result.proposals == ()


def test_a_producer_insufficient_candidates_status_is_insufficient_even_with_sixteen() -> None:
    study = StudyNumbers(
        pbo=D("0.10"), pbo_status=PboStatus.INSUFFICIENT_CANDIDATES, candidate_count=16
    )
    outcome = _one(_cand(), study)
    assert (outcome.verdict, outcome.reasons) == (
        TrialVerdict.INSUFFICIENT,
        (GateReason.PBO_TOO_FEW_CANDIDATES,),
    )


def test_the_pbo_status_is_closed_data_without_a_default() -> None:
    with pytest.raises(TypeError, match=r"pbo_status must be a PboStatus"):
        StudyNumbers(pbo=D("0.10"), pbo_status="NO_EDGE", candidate_count=16)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"pbo_status"):
        StudyNumbers(pbo=D("0.10"), candidate_count=16)  # type: ignore[call-arg]
    assert [s.value for s in PboStatus] == ["ESTIMATE", "NO_EDGE", "INSUFFICIENT_CANDIDATES"]
