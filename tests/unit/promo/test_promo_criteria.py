"""Absolute gate criteria and the persistence kernel (learning plan LE13e): promo_criteria.

Synthetic cases with known answers; the oracles (directions, template values, required keys)
are spelled here from LEARNING_RESEARCH 8.2/8.3 and plan 5.9, never read back from the module.
Each boundary is graded exactly at the bound and one step beyond, each required key is removed
and mistyped, each floor-protected key carries a waiver, the persistence count is reset by a
failure, and each guard has a control that runs the real kernel and a mutant that turns it RED.
"""

import ast
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal, DecimalException
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES
from trader_domain import promo_criteria
from trader_domain.promo_criteria import (
    DAY_NS,
    NOT_REQUIRED,
    NS_PER_SECOND,
    REQUIRE_ITEMS,
    TEMPLATE_LR83,
    TEMPLATE_PLAN59,
    Gate,
    GateCode,
    GateCriterion,
    GateEvaluation,
    GateEvidence,
    GateStatus,
    GateTiming,
    WaiverRefusedError,
    advance_persistence,
    evaluate_gate,
    required_keys,
)
from trader_domain.promo_gate import GateRefusal, PromoGateError, RowOutcome

D = Decimal
GATES: Final = tuple(Gate)
LAB: Final = Gate.LAB_TO_PAPER
PAPER: Final = Gate.PAPER_TO_SHADOW

# --- oracles spelled from the documents ---------------------------------------------------------

GATE_ITEMS: Final = (
    "min_trades",
    "min_days",
    "min_distinct_regimes",
    "min_expectancy_lcb_R",
    "max_drawdown_fraction",
    "max_slippage_model_error",
    "max_unresolved_incidents",
)
REQUIRE: Final = (
    "oos_expectancy_lcb_R",
    "wf_positive_window_fraction",
    "wf_degradation_ratio",
    "param_stability_ratio",
    "stress_expectancy_lcb_R",
    "mc_drawdown_pctl_fraction",
    "baseline_p",
    "dsr_min",
    "pbo_max",
    "leakage_flags",
)
AT_LEAST: Final = frozenset(
    {
        "min_trades",
        "min_days",
        "min_distinct_regimes",
        "min_expectancy_lcb_R",
        "oos_expectancy_lcb_R",
        "wf_positive_window_fraction",
        "wf_degradation_ratio",
        "param_stability_ratio",
        "stress_expectancy_lcb_R",
        "dsr_min",
    }
)
COUNT_ITEMS: Final = frozenset(
    {"min_trades", "min_distinct_regimes", "max_unresolved_incidents", "leakage_flags"}
)
REQUIRED_MINIMUMS: Final = ("min_trades", "min_days", "min_distinct_regimes")
TABLE_83: Final = {
    "lab_to_paper": ("200", "365", "3", "0.0", "0.20", NOT_REQUIRED, "0"),
    "observe_to_paper": ("30", "7", "1", NOT_REQUIRED, NOT_REQUIRED, NOT_REQUIRED, "0"),
    "paper_to_shadow": ("50", "21", "2", "-0.10", "0.15", "0.50", "0"),
    "shadow_to_controlled_live": ("100", "30", "2", "0.0", "0.12", "0.35", "0"),
    "controlled_live_to_full_live": ("100", "45", "2", "0.0", "0.10", "0.25", "0"),
}
REQUIRE_83: Final = ("0.0", "0.6", "0.5", "0.6", "0.0", "0.30", "0.05", "0.95", "0.20", "0")
DWELL: Final = {"PAPER": 604800, "SHADOW": 1209600, "CONTROLLED_LIVE": 1814400}
HELD: Final = {
    "lab_to_paper": None,
    "observe_to_paper": None,
    "paper_to_shadow": "PAPER",
    "shadow_to_controlled_live": "SHADOW",
    "controlled_live_to_full_live": "CONTROLLED_LIVE",
}
STEP: Final = D("1E-20")  # every bound plus or minus STEP is exact at precision 28
LATE: Final = 10_000_000 * NS_PER_SECOND  # beyond every dwell and cooldown of the template
AFTER_DWELL: Final = GateTiming(now_ns=LATE, stage_entered_ns=0)


def _key(gate: Gate | str, item: str) -> str:
    if item in REQUIRE:
        return f"promo.gate.lab_to_paper.require.{item}"
    return f"promo.gate.{Gate(gate).value}.{item}"


def _expected_keys(gate: Gate) -> tuple[str, ...]:
    keys = [_key(gate, item) for item in GATE_ITEMS]
    if gate is LAB:
        keys += [_key(gate, item) for item in REQUIRE]
    if gate is PAPER:
        keys.append("promo.ci_level")
    keys.append("promo.persistence_windows")
    stage = HELD[gate.value]
    if stage is not None:
        keys.append(f"promo.min_dwell_s.{stage}")
    keys.append("promo.cooldown_s.after_demotion")
    return tuple(keys)


def _policy(**changes: object) -> dict[str, object]:
    values: dict[str, object] = dict(TEMPLATE_LR83)
    values.update(changes)
    return values


def _at_bounds(gate: Gate, values: Mapping[str, object], floor: int = 1) -> GateEvidence:
    """Evidence exactly at every bound; a waived item gets a value that would fail it."""

    def bound(item: str, failing: Decimal) -> Decimal:
        value = values[_key(gate, item)]
        return failing if value == NOT_REQUIRED else D(str(value))

    lab = {item: bound(item, D(-100)) for item in REQUIRE} if gate is LAB else {}
    return GateEvidence(
        trades=max(int(bound("min_trades", D(0))), floor),
        span_ns=int(bound("min_days", D(0))) * DAY_NS,
        distinct_regimes=int(bound("min_distinct_regimes", D(0))),
        unresolved_incidents=int(bound("max_unresolved_incidents", D(99))),
        expectancy_lcb_r=bound("min_expectancy_lcb_R", D(-100)),
        drawdown_fraction=bound("max_drawdown_fraction", D(5)),
        slippage_model_error=bound("max_slippage_model_error", D(5)),
        lab=lab,
        e_value=D(20) if gate is PAPER else None,
    )


def _evaluate(
    gate: Gate,
    values: Mapping[str, object],
    evidence: GateEvidence | None = None,
    *,
    timing: GateTiming | None = None,
    floor: int = 1,
    count: int = 0,
    counted: bool = True,
) -> GateEvaluation:
    return evaluate_gate(
        gate,
        values,
        _at_bounds(gate, values, floor) if evidence is None else evidence,
        GateTiming(now_ns=LATE, stage_entered_ns=0) if timing is None else timing,
        min_n_floor=floor,
        persistence_count=count,
        counted=counted,
    )


def _replace(evidence: GateEvidence, item: str, value: Decimal | int | None) -> GateEvidence:
    fields: dict[str, Any] = {
        "trades": evidence.trades,
        "span_ns": evidence.span_ns,
        "distinct_regimes": evidence.distinct_regimes,
        "unresolved_incidents": evidence.unresolved_incidents,
        "expectancy_lcb_r": evidence.expectancy_lcb_r,
        "drawdown_fraction": evidence.drawdown_fraction,
        "slippage_model_error": evidence.slippage_model_error,
        "lab": dict(evidence.lab),
        "e_value": evidence.e_value,
    }
    names = {
        "min_trades": "trades",
        "min_days": "span_ns",
        "min_distinct_regimes": "distinct_regimes",
        "max_unresolved_incidents": "unresolved_incidents",
        "min_expectancy_lcb_R": "expectancy_lcb_r",
        "max_drawdown_fraction": "drawdown_fraction",
        "max_slippage_model_error": "slippage_model_error",
        "e_value_absolute": "e_value",
    }
    if item in REQUIRE:
        lab = dict(evidence.lab)
        assert value is not None
        lab[item] = D(value)
        fields["lab"] = lab
    else:
        fields[names[item]] = value
    return GateEvidence(**fields)


def _beyond(evidence: GateEvidence, item: str) -> GateEvidence:
    """``evidence`` with ``item`` moved one step past its bound."""
    sign = -1 if item in AT_LEAST else 1
    if item == "min_days":
        return _replace(evidence, item, evidence.span_ns - 1)
    current = {
        "min_trades": evidence.trades,
        "min_distinct_regimes": evidence.distinct_regimes,
        "max_unresolved_incidents": evidence.unresolved_incidents,
        "min_expectancy_lcb_R": evidence.expectancy_lcb_r,
        "max_drawdown_fraction": evidence.drawdown_fraction,
        "max_slippage_model_error": evidence.slippage_model_error,
    }.get(item, evidence.lab.get(item))
    assert current is not None
    if item in COUNT_ITEMS and item not in REQUIRE:
        return _replace(evidence, item, int(current) + sign)
    step = D(1) if item in COUNT_ITEMS else STEP
    return _replace(evidence, item, D(current) + sign * step)


def _graded_items(gate: Gate) -> list[str]:
    items = [item for item in GATE_ITEMS if TEMPLATE_LR83[_key(gate, item)] != NOT_REQUIRED]
    return items + (list(REQUIRE) if gate is LAB else [])


BOUNDARY_CASES: Final = [(gate, item) for gate in GATES for item in _graded_items(gate)]
MISSING_CASES: Final = [(gate, key) for gate in GATES for key in _expected_keys(gate)]

# --- the template golden ------------------------------------------------------------------------


def test_the_lr83_template_is_the_document_table_and_key_table() -> None:
    expected: dict[str, object] = {}
    for gate, row in TABLE_83.items():
        for item, text in zip(GATE_ITEMS, row, strict=True):
            expected[f"promo.gate.{gate}.{item}"] = text if text == NOT_REQUIRED else D(text)
    for item, text in zip(REQUIRE, REQUIRE_83, strict=True):
        expected[f"promo.gate.lab_to_paper.require.{item}"] = D(text)
    expected["promo.ci_level"] = D("0.95")
    expected["promo.persistence_windows"] = D(3)
    expected["promo.eval_interval_s"] = D(86400)
    for stage, seconds in DWELL.items():
        expected[f"promo.min_dwell_s.{stage}"] = D(seconds)
    expected["promo.cooldown_s.after_demotion"] = D(1209600)
    assert dict(TEMPLATE_LR83) == expected
    # Decimal equality ignores the exponent; the spelling is the document's too.
    assert {k: str(v) for k, v in TEMPLATE_LR83.items()} == {k: str(v) for k, v in expected.items()}


def test_the_plan59_template_differs_only_by_the_paper_forward_floors() -> None:
    changed = {k for k in TEMPLATE_LR83 if TEMPLATE_PLAN59[k] != TEMPLATE_LR83[k]}
    assert set(TEMPLATE_PLAN59) == set(TEMPLATE_LR83)
    assert changed == {
        "promo.gate.paper_to_shadow.min_trades",
        "promo.gate.paper_to_shadow.min_days",
    }
    assert [TEMPLATE_PLAN59[k] for k in sorted(changed)] == [D(14), D(100)]
    # plan 5.9 PAPER forward: 2 regimes, the same number as the 8.3 paper_to_shadow row
    assert TEMPLATE_PLAN59["promo.gate.paper_to_shadow.min_distinct_regimes"] == D(2)
    # plan 5.9 LAB to PAPER: 200 trades, 365 days, 3 regimes, as 8.3; alpha 0.05 = 1 - 0.95
    assert [TEMPLATE_PLAN59[_key(LAB, item)] for item in REQUIRED_MINIMUMS] == [
        D(200),
        D(365),
        D(3),
    ]
    assert D(1) - D(str(TEMPLATE_PLAN59["promo.ci_level"])) == D("0.05")


@pytest.mark.parametrize("gate", GATES)
def test_the_required_keys_of_each_gate_are_the_closed_document_list(gate: Gate) -> None:
    assert required_keys(gate) == _expected_keys(gate)
    assert set(required_keys(gate)) <= set(TEMPLATE_LR83)
    assert REQUIRE_ITEMS == REQUIRE


def test_the_gates_are_the_closed_set_of_lr83() -> None:
    assert [gate.value for gate in Gate] == list(TABLE_83)


# --- a passing evaluation and the boundaries ----------------------------------------------------


@pytest.mark.parametrize("template", [TEMPLATE_LR83, TEMPLATE_PLAN59])
@pytest.mark.parametrize("gate", GATES)
def test_evidence_exactly_at_every_bound_passes_after_the_persistence_windows(
    gate: Gate, template: Mapping[str, object]
) -> None:
    first = _evaluate(gate, template)
    assert (first.status, first.code, first.persistence_count) == (
        GateStatus.HOLD,
        GateCode.PERSISTENCE_PENDING,
        1,
    )
    assert first.failed == ()
    third = _evaluate(gate, template, count=2)
    assert (third.status, third.code, third.persistence_count) == (
        GateStatus.PASSED,
        GateCode.CRITERIA_PASSED,
        3,
    )
    expected = [GateCriterion(item) for item in GATE_ITEMS]
    if gate is LAB:
        expected += [GateCriterion(item) for item in REQUIRE]
    if gate is PAPER:
        expected.append(GateCriterion.E_VALUE_ABSOLUTE)
    assert [row.criterion for row in third.rows] == expected


@pytest.mark.parametrize(("gate", "item"), BOUNDARY_CASES)
def test_each_criterion_passes_at_its_bound_and_fails_one_step_beyond(
    gate: Gate, item: str
) -> None:
    at = _at_bounds(gate, TEMPLATE_LR83)
    assert _evaluate(gate, TEMPLATE_LR83, at).failed == ()
    beyond = _evaluate(gate, TEMPLATE_LR83, _beyond(at, item))
    assert beyond.failed == (GateCriterion(item),)
    assert (beyond.status, beyond.code, beyond.persistence_count) == (
        GateStatus.HOLD,
        GateCode.CRITERIA_FAILED,
        0,
    )


def test_the_days_bound_is_recorded_in_nanoseconds() -> None:
    row = _evaluate(PAPER, TEMPLATE_LR83).rows[1]
    assert row.criterion is GateCriterion.MIN_DAYS
    assert (row.observed, row.bound) == (D(21 * DAY_NS), D(21 * DAY_NS))


@pytest.mark.parametrize(
    ("e_value", "outcome"),
    [
        (D(20), RowOutcome.PASSED),
        (D("20.000"), RowOutcome.PASSED),
        (D(20) - STEP, RowOutcome.FAILED),
        (D("19.99999999999999999999999999999999999999"), RowOutcome.FAILED),
        (D(0), RowOutcome.FAILED),
        (None, RowOutcome.FAILED),
    ],
)
def test_the_paper_forward_e_value_passes_exactly_at_one_over_alpha(
    e_value: Decimal | None, outcome: RowOutcome
) -> None:
    evidence = _replace(_at_bounds(PAPER, TEMPLATE_LR83), "e_value_absolute", e_value)
    row = _evaluate(PAPER, TEMPLATE_LR83, evidence).rows[-1]
    assert row.criterion is GateCriterion.E_VALUE_ABSOLUTE
    assert (row.outcome, row.observed, row.bound) == (outcome, e_value, D("0.05"))


def test_the_e_value_level_follows_the_interval_level() -> None:
    values = _policy(**{"promo.ci_level": D("0.99")})
    evidence = _at_bounds(PAPER, values)
    assert _evaluate(PAPER, values, evidence).failed == (GateCriterion.E_VALUE_ABSOLUTE,)
    assert _evaluate(PAPER, values, _replace(evidence, "e_value_absolute", D(100))).failed == ()


def test_only_the_paper_forward_gate_grades_an_e_value() -> None:
    for gate in GATES:
        names = [row.criterion for row in _evaluate(gate, TEMPLATE_LR83).rows]
        assert (GateCriterion.E_VALUE_ABSOLUTE in names) is (gate is PAPER)


@pytest.mark.parametrize(
    "item",
    ["min_expectancy_lcb_R", "max_drawdown_fraction", "max_slippage_model_error"],
)
def test_a_missing_observed_number_fails_its_criterion_and_is_never_zero(item: str) -> None:
    evidence = _replace(_at_bounds(PAPER, TEMPLATE_LR83), item, None)
    assert _evaluate(PAPER, TEMPLATE_LR83, evidence).failed == (GateCriterion(item),)


def test_a_missing_lab_item_fails_its_criterion() -> None:
    evidence = _at_bounds(LAB, TEMPLATE_LR83)
    lab = {k: v for k, v in evidence.lab.items() if k != "dsr_min"}
    evidence = GateEvidence(
        trades=evidence.trades,
        span_ns=evidence.span_ns,
        distinct_regimes=evidence.distinct_regimes,
        unresolved_incidents=evidence.unresolved_incidents,
        expectancy_lcb_r=evidence.expectancy_lcb_r,
        drawdown_fraction=evidence.drawdown_fraction,
        lab=lab,
    )
    assert _evaluate(LAB, TEMPLATE_LR83, evidence).failed == (GateCriterion.DSR_MIN,)


# --- floors -------------------------------------------------------------------------------------


def test_the_sample_count_floor_is_the_max_of_policy_and_independent_observations() -> None:
    floor = 60  # above the paper_to_shadow sample-count policy minimum
    at = _at_bounds(PAPER, TEMPLATE_LR83, floor=floor)
    assert _evaluate(PAPER, TEMPLATE_LR83, at, floor=floor).failed == ()
    beyond = _evaluate(PAPER, TEMPLATE_LR83, _beyond(at, "min_trades"), floor=floor)
    assert beyond.failed == (GateCriterion.MIN_TRADES,)
    row = next(row for row in beyond.rows if row.criterion is GateCriterion.MIN_TRADES)
    assert row.bound == D(60)


def test_a_lower_sample_policy_has_no_effect_below_the_observation_floor() -> None:
    values = _policy(**{_key(PAPER, "min_trades"): D(0)})
    at = _at_bounds(PAPER, values, floor=30)
    assert _evaluate(PAPER, values, at, floor=30).failed == ()
    assert _evaluate(PAPER, values, _beyond(at, "min_trades"), floor=30).failed == (
        GateCriterion.MIN_TRADES,
    )


def test_the_observation_floor_never_changes_required_day_or_regime_units() -> None:
    """Thirty observations need not create thirty regimes or thirty elapsed days.

    The human policy still requires its full calendar span and regime coverage: the
    one-nanosecond and one-regime negative controls refuse even with enough samples.
    """
    values = _policy(**{_key(PAPER, "min_trades"): D(0)})
    at = _at_bounds(PAPER, values, floor=30)
    assert (at.trades, at.span_ns, at.distinct_regimes) == (30, 21 * DAY_NS, 2)
    result = _evaluate(PAPER, values, at, floor=30)
    assert result.failed == ()
    day = next(row for row in result.rows if row.criterion is GateCriterion.MIN_DAYS)
    regime = next(row for row in result.rows if row.criterion is GateCriterion.MIN_DISTINCT_REGIMES)
    assert (day.bound, day.waived) == (D(21 * DAY_NS), False)
    assert (regime.bound, regime.waived) == (D(2), False)
    assert _evaluate(PAPER, values, _beyond(at, "min_days"), floor=30).failed == (
        GateCriterion.MIN_DAYS,
    )
    assert _evaluate(PAPER, values, _beyond(at, "min_distinct_regimes"), floor=30).failed == (
        GateCriterion.MIN_DISTINCT_REGIMES,
    )


def test_a_policy_floor_above_the_evidence_floor_governs() -> None:
    at = _at_bounds(PAPER, TEMPLATE_LR83, floor=30)
    assert at.trades == 50
    assert _evaluate(PAPER, TEMPLATE_LR83, _beyond(at, "min_trades"), floor=30).failed == (
        GateCriterion.MIN_TRADES,
    )


@pytest.mark.parametrize("bad", [0, -1, True, D(30), "30", None])
def test_the_evidence_floor_must_be_a_positive_integer(bad: Any) -> None:
    with pytest.raises(PromoGateError) as caught:
        evaluate_gate(
            PAPER,
            TEMPLATE_LR83,
            _at_bounds(PAPER, TEMPLATE_LR83),
            GateTiming(now_ns=LATE, stage_entered_ns=0),
            min_n_floor=bad,
            persistence_count=0,
            counted=True,
        )
    assert (caught.value.code, caught.value.key) == (GateRefusal.INPUT, "inv.evidence.min_n_floor")


# --- missing keys and waivers -------------------------------------------------------------------


@pytest.mark.parametrize(("gate", "key"), MISSING_CASES)
def test_each_missing_key_is_policy_incomplete(gate: Gate, key: str) -> None:
    values = _policy()
    del values[key]
    with pytest.raises(PromoGateError) as caught:
        _evaluate(gate, values, _at_bounds(gate, TEMPLATE_LR83))
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)
    assert type(caught.value) is PromoGateError


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("promo.gate.paper_to_shadow.min_trades", 50),
        ("promo.gate.paper_to_shadow.min_trades", D("50.5")),
        ("promo.gate.paper_to_shadow.min_trades", D(-1)),
        ("promo.gate.paper_to_shadow.min_days", D("NaN")),
        ("promo.gate.paper_to_shadow.min_expectancy_lcb_R", 0.0),
        ("promo.gate.paper_to_shadow.min_expectancy_lcb_R", D("Infinity")),
        ("promo.gate.paper_to_shadow.max_drawdown_fraction", D("-0.01")),
        ("promo.gate.paper_to_shadow.max_drawdown_fraction", D("1.01")),
        ("promo.gate.paper_to_shadow.max_unresolved_incidents", D("0.5")),
        ("promo.gate.paper_to_shadow.max_slippage_model_error", "not_required"),
        ("promo.gate.paper_to_shadow.max_slippage_model_error", None),
        ("promo.ci_level", D(1)),
        ("promo.ci_level", D(0)),
        ("promo.persistence_windows", D(0)),
        ("promo.persistence_windows", D("2.5")),
        ("promo.min_dwell_s.PAPER", D(-1)),
        ("promo.cooldown_s.after_demotion", D("0.5")),
    ],
)
def test_a_value_of_another_type_or_outside_its_domain_is_policy_incomplete(
    key: str, value: object
) -> None:
    with pytest.raises(PromoGateError) as caught:
        _evaluate(PAPER, _policy(**{key: value}), _at_bounds(PAPER, TEMPLATE_LR83))
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("promo.gate.lab_to_paper.require.leakage_flags", D("0.5")),
        ("promo.gate.lab_to_paper.require.pbo_max", D("-0.1")),
        ("promo.gate.lab_to_paper.require.dsr_min", "0.95"),
        # FRACTION [0, 1] (review p16 r2 gate-criteria-r2b; baseline_p = 7 was its probe)
        ("promo.gate.lab_to_paper.require.baseline_p", D(7)),
        ("promo.gate.lab_to_paper.require.baseline_p", D("1.0000000001")),
        ("promo.gate.lab_to_paper.require.pbo_max", D("1.01")),
        ("promo.gate.lab_to_paper.require.mc_drawdown_pctl_fraction", D("1.5")),
        ("promo.gate.lab_to_paper.require.mc_drawdown_pctl_fraction", D("-0.01")),
        ("promo.gate.lab_to_paper.require.wf_positive_window_fraction", D("-0.1")),
        ("promo.gate.lab_to_paper.require.wf_positive_window_fraction", D("1.1")),
        # dsr_min is a probability: PLAN LE12 verified the DSR formula (review p16 r3d MINOR 1)
        ("promo.gate.lab_to_paper.require.dsr_min", D("-0.5")),
        ("promo.gate.lab_to_paper.require.dsr_min", D("1.5")),
    ],
)
def test_a_bad_lab_require_value_is_policy_incomplete(key: str, value: object) -> None:
    """Mutant of the dsr_min rows: its spec left ANY (``dsr_any``, GUARDS_R4)."""
    values = _policy(**{key: value})
    evidence = _at_bounds(LAB, TEMPLATE_LR83)
    with pytest.raises(PromoGateError) as caught:
        evaluate_gate(
            LAB, values, evidence, AFTER_DWELL, min_n_floor=1, persistence_count=0, counted=True
        )
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)


def _protected_keys(gate: Gate) -> list[str]:
    keys = [_key(gate, item) for item in REQUIRED_MINIMUMS]
    if gate is PAPER:
        keys.append("promo.ci_level")
    keys.append("promo.persistence_windows")
    stage = HELD[gate.value]
    if stage is not None:
        keys.append(f"promo.min_dwell_s.{stage}")
    return [*keys, "promo.cooldown_s.after_demotion"]


def _waivable_keys(gate: Gate) -> list[str]:
    keys = [_key(gate, item) for item in GATE_ITEMS if item not in REQUIRED_MINIMUMS]
    return keys + ([_key(gate, item) for item in REQUIRE] if gate is LAB else [])


PROTECTED_CASES: Final = [(gate, key) for gate in GATES for key in _protected_keys(gate)]
WAIVABLE_CASES: Final = [(gate, key) for gate in GATES for key in _waivable_keys(gate)]


def test_protected_and_waivable_keys_partition_the_required_keys() -> None:
    for gate in GATES:
        assert sorted(_protected_keys(gate) + _waivable_keys(gate)) == sorted(required_keys(gate))


@pytest.mark.parametrize(("gate", "key"), PROTECTED_CASES)
def test_a_waiver_on_a_floor_protected_key_is_refused(gate: Gate, key: str) -> None:
    with pytest.raises(WaiverRefusedError) as caught:
        _evaluate(gate, _policy(**{key: NOT_REQUIRED}), _at_bounds(gate, TEMPLATE_LR83))
    assert isinstance(caught.value, PromoGateError)
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)


@pytest.mark.parametrize(("gate", "key"), WAIVABLE_CASES)
def test_a_waiver_on_a_waivable_criterion_is_applied_and_recorded(gate: Gate, key: str) -> None:
    values = _policy(**{key: NOT_REQUIRED})
    item = key.rsplit(".", 1)[1]
    failing = _beyond(_at_bounds(gate, TEMPLATE_LR83), item)
    result = _evaluate(gate, values, failing)
    assert result.failed == ()
    assert GateCriterion(item) in result.waived
    row = next(row for row in result.rows if row.criterion.value == item)
    assert (row.outcome, row.waived, row.bound) == (RowOutcome.NOT_APPLIED, True, None)


def test_the_observe_template_records_its_three_waivers() -> None:
    result = _evaluate(Gate.OBSERVE_TO_PAPER, TEMPLATE_LR83)
    assert result.waived == (
        GateCriterion.MIN_EXPECTANCY_LCB_R,
        GateCriterion.MAX_DRAWDOWN_FRACTION,
        GateCriterion.MAX_SLIPPAGE_MODEL_ERROR,
    )


# --- dwell, cooldown and persistence ------------------------------------------------------------


@pytest.mark.parametrize(("gate", "stage"), [(g, HELD[g.value]) for g in GATES])
def test_the_dwell_holds_until_exactly_the_dwell_of_the_held_stage(
    gate: Gate, stage: str | None
) -> None:
    dwell_ns = 0 if stage is None else DWELL[stage] * NS_PER_SECOND
    start = 5 * NS_PER_SECOND
    exact = GateTiming(now_ns=start + dwell_ns, stage_entered_ns=start)
    assert _evaluate(gate, TEMPLATE_LR83, timing=exact, count=1).persistence_count == 2
    if stage is None:
        return
    early = GateTiming(now_ns=start + dwell_ns - 1, stage_entered_ns=start)
    held = _evaluate(gate, TEMPLATE_LR83, timing=early, count=2)
    assert (held.status, held.code, held.rows, held.persistence_count) == (
        GateStatus.HOLD,
        GateCode.DWELL_NOT_MET,
        (),
        2,
    )
    assert held.code.value == "PROMO.DWELL_NOT_MET"


def test_the_cooldown_after_a_demotion_holds_until_exactly_its_end() -> None:
    cooldown = 1209600 * NS_PER_SECOND
    exact = GateTiming(now_ns=cooldown + 7, stage_entered_ns=0, last_demotion_ns=7)
    assert _evaluate(LAB, TEMPLATE_LR83, timing=exact).code is GateCode.PERSISTENCE_PENDING
    early = GateTiming(now_ns=cooldown + 6, stage_entered_ns=0, last_demotion_ns=7)
    held = _evaluate(LAB, TEMPLATE_LR83, timing=early, count=1)
    assert (held.code, held.persistence_count) == (GateCode.DWELL_NOT_MET, 1)


def test_the_policy_is_refused_before_the_dwell_is_looked_at() -> None:
    values = _policy()
    del values["promo.gate.paper_to_shadow.min_trades"]
    early = GateTiming(now_ns=1, stage_entered_ns=0)
    with pytest.raises(PromoGateError):
        _evaluate(PAPER, values, _at_bounds(PAPER, TEMPLATE_LR83), timing=early)


def test_a_failed_evaluation_resets_the_persistence_count() -> None:
    at = _at_bounds(PAPER, TEMPLATE_LR83)
    failing = _beyond(at, "max_drawdown_fraction")
    sequence = [at, at, failing, at, at, at]
    counts: list[int] = []
    statuses: list[GateStatus] = []
    count = 0
    for evidence in sequence:
        result = _evaluate(PAPER, TEMPLATE_LR83, evidence, count=count)
        count = result.persistence_count
        counts.append(count)
        statuses.append(result.status)
    assert counts == [1, 2, 0, 1, 2, 3]
    assert statuses == [GateStatus.HOLD] * 5 + [GateStatus.PASSED]


def test_a_passing_evaluation_that_does_not_count_keeps_the_count() -> None:
    kept = _evaluate(PAPER, TEMPLATE_LR83, count=2, counted=False)
    assert (kept.status, kept.persistence_count) == (GateStatus.HOLD, 2)
    failing = _beyond(_at_bounds(PAPER, TEMPLATE_LR83), "min_trades")
    assert _evaluate(PAPER, TEMPLATE_LR83, failing, count=2, counted=False).persistence_count == 0


@pytest.mark.parametrize("windows", [1, 2, 5])
def test_the_gate_passes_exactly_at_the_persistence_windows(windows: int) -> None:
    values = _policy(**{"promo.persistence_windows": D(windows)})
    if windows > 1:
        before = _evaluate(PAPER, values, count=windows - 2)
        assert (before.status, before.persistence_count) == (GateStatus.HOLD, windows - 1)
    reached = _evaluate(PAPER, values, count=windows - 1)
    assert (reached.status, reached.persistence_count) == (GateStatus.PASSED, windows)


@pytest.mark.parametrize(
    ("count", "passed", "counted", "expected"),
    [
        (0, True, True, 1),
        (4, True, True, 5),
        (4, True, False, 4),
        (4, False, True, 0),
        (4, False, False, 0),
    ],
)
def test_advance_persistence(count: int, passed: bool, counted: bool, expected: int) -> None:
    assert advance_persistence(count, passed=passed, counted=counted) == expected


@pytest.mark.parametrize(
    ("count", "passed", "counted"),
    [(-1, True, True), (True, True, True), (0, 1, True), (0, True, None)],
)
def test_advance_persistence_refuses_a_malformed_input(
    count: Any, passed: Any, counted: Any
) -> None:
    with pytest.raises(PromoGateError) as caught:
        advance_persistence(count, passed=passed, counted=counted)
    assert caught.value.code is GateRefusal.INPUT


# --- input refusals -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"trades": -1},
        {"trades": True},
        {"span_ns": D(1)},
        {"distinct_regimes": None},
        {"unresolved_incidents": 0.0},
        {"expectancy_lcb_r": 0.5},
        {"drawdown_fraction": D("NaN")},
        {"slippage_model_error": "0.1"},
        {"lab": {"unknown_item": D(0)}},
        {"lab": {"dsr_min": 0.95}},
        {"lab": [("dsr_min", D(1))]},
        {"e_value": D("Infinity")},
        {"e_value": 20},
    ],
)
def test_evidence_refuses_a_malformed_value(fields: dict[str, Any]) -> None:
    base: dict[str, Any] = {
        "trades": 1,
        "span_ns": 1,
        "distinct_regimes": 1,
        "unresolved_incidents": 0,
    }
    with pytest.raises(PromoGateError) as caught:
        GateEvidence(**{**base, **fields})
    assert caught.value.code is GateRefusal.INPUT


def test_evidence_refuses_a_negative_e_value() -> None:
    with pytest.raises(PromoGateError) as caught:
        GateEvidence(trades=1, span_ns=1, distinct_regimes=1, unresolved_incidents=0, e_value=D(-1))
    assert caught.value.code is GateRefusal.NEGATIVE_E


@pytest.mark.parametrize(
    ("now", "entered", "demoted"),
    [
        (5, 6, None),
        (5, 0, 6),
        (-1, 0, None),
        (5, -1, None),
        (5, 0, -1),
        (D(5), 0, None),
        (5, 0, True),
    ],
)
def test_timing_refuses_an_impossible_order_or_type(now: Any, entered: Any, demoted: Any) -> None:
    with pytest.raises(PromoGateError) as caught:
        GateTiming(now_ns=now, stage_entered_ns=entered, last_demotion_ns=demoted)
    assert caught.value.code is GateRefusal.INPUT


@pytest.mark.parametrize(
    "change",
    [
        {"gate": "paper_to_shadow"},
        {"values": [("promo.ci_level", D("0.95"))]},
        {"evidence": object()},
        {"timing": (LATE, 0)},
        {"persistence_count": -1},
        {"persistence_count": True},
        {"counted": 1},
    ],
)
def test_evaluate_gate_refuses_a_malformed_argument(change: dict[str, object]) -> None:
    args: dict[str, Any] = {
        "gate": PAPER,
        "values": TEMPLATE_LR83,
        "evidence": _at_bounds(PAPER, TEMPLATE_LR83),
        "timing": GateTiming(now_ns=LATE, stage_entered_ns=0),
        "min_n_floor": 1,
        "persistence_count": 0,
        "counted": True,
    }
    args.update(change)
    with pytest.raises(PromoGateError) as caught:
        evaluate_gate(**args)
    assert caught.value.code is GateRefusal.INPUT


def test_required_keys_refuses_a_gate_name_string() -> None:
    with pytest.raises(PromoGateError):
        required_keys("paper_to_shadow")  # type: ignore[arg-type]


# --- review p16 r2 (gate-criteria-r2b): frozen lab copy, exact policy quantities, FRACTION ------

FRACTION_ITEMS: Final = (  # a probability or a share: LR 6.2, 6.3, 8.1, LR-45, plan 5.9, LE12
    "max_drawdown_fraction",
    "wf_positive_window_fraction",
    "mc_drawdown_pctl_fraction",
    "baseline_p",
    "dsr_min",
    "pbo_max",
)
ANY_READINGS: Final = ("wf_degradation_ratio", "param_stability_ratio")
HUGE_DAYS: Final = D("1E+999990")  # days x DAY_NS overflows the exact context
LONG_DAYS: Final = D("9" * 4090)  # days x DAY_NS has more digits than the precision 4096
HUGE_CI: Final = D("0.5" + "0" * 5000 + "1")  # 1 - level has more digits than the precision
EARLY: Final = GateTiming(now_ns=1, stage_entered_ns=0)  # inside the PAPER dwell


def _fraction_gate(item: str) -> Gate:
    return LAB if item in REQUIRE else PAPER


def _lab_evidence(dsr_min: Decimal) -> tuple[dict[str, Any], GateEvidence]:
    """LAB evidence at every bound but ``dsr_min``, built on a ``lab`` dict the caller keeps."""
    at = _at_bounds(LAB, TEMPLATE_LR83)
    source: dict[str, Any] = {**at.lab, "dsr_min": dsr_min}
    evidence = GateEvidence(
        trades=at.trades,
        span_ns=at.span_ns,
        distinct_regimes=at.distinct_regimes,
        unresolved_incidents=at.unresolved_incidents,
        expectancy_lcb_r=at.expectancy_lcb_r,
        drawdown_fraction=at.drawdown_fraction,
        slippage_model_error=at.slippage_model_error,
        lab=source,
    )
    return source, evidence


def _refused_naming(
    values: Mapping[str, object], gate: Gate, key: str, timing: GateTiming | None = None
) -> bool:
    """Whether evaluating ``gate`` under ``values`` is SYS.POLICY_INCOMPLETE naming ``key``."""
    try:
        _evaluate(gate, values, _at_bounds(gate, TEMPLATE_LR83), timing=timing)
    except PromoGateError as error:
        return (error.code, error.key) == (GateRefusal.POLICY_INCOMPLETE, key)
    except DecimalException:
        return False
    return False


def test_the_lab_mapping_is_a_frozen_copy_taken_at_construction() -> None:
    """Review probe: ``lab['dsr_min'] = '5'`` after construction was graded PASSED.

    Mutant: GateEvidence keeps the caller's ``lab`` mapping by reference (``_lab_by_reference``).
    """
    source, evidence = _lab_evidence(D("0.5"))  # below dsr_min 0.95, so it fails
    source["dsr_min"] = "5"
    del source["pbo_max"]
    result = _evaluate(LAB, TEMPLATE_LR83, evidence)
    assert result.failed == (GateCriterion.DSR_MIN,)
    row = next(row for row in result.rows if row.criterion is GateCriterion.DSR_MIN)
    assert row.observed == D("0.5")
    assert type(evidence.lab) is MappingProxyType
    assert dict(evidence.lab) == {**_at_bounds(LAB, TEMPLATE_LR83).lab, "dsr_min": D("0.5")}
    frozen: Any = evidence.lab
    with pytest.raises(TypeError):
        frozen["dsr_min"] = D(5)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("promo.gate.paper_to_shadow.min_days", HUGE_DAYS),
        ("promo.gate.paper_to_shadow.min_days", LONG_DAYS),
        ("promo.ci_level", HUGE_CI),
    ],
    ids=["days-overflow", "days-too-long", "ci-level-too-long"],
)
@pytest.mark.parametrize("timing", [EARLY, AFTER_DWELL], ids=["inside-dwell", "after-dwell"])
def test_a_policy_value_the_exact_context_cannot_hold_is_refused_naming_its_key(
    key: str, value: Decimal, timing: GateTiming
) -> None:
    """Review probe: min_days 1E+999990 gave INEXACT with key None, and only after the dwell.

    Mutant: ``_days_ns`` or ``_alpha`` without its refusal (the raw decimal error escapes), or
    the conversion moved back into grading (no refusal inside the dwell, INEXACT after it).
    The values, the evidence and the timing are built before ``pytest.raises``; only the target
    call is inside it (review p16 r3d MINOR 4).
    """
    values = _policy(**{key: value})
    evidence = _at_bounds(PAPER, TEMPLATE_LR83)
    with pytest.raises(PromoGateError) as caught:
        evaluate_gate(
            PAPER, values, evidence, timing, min_n_floor=1, persistence_count=0, counted=True
        )
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)
    assert type(caught.value) is PromoGateError


def test_a_huge_observation_floor_stays_exact_and_never_changes_other_units() -> None:
    """A huge count cannot overflow a duration conversion or inflate regime categories."""
    floor = 10**5000
    result = _evaluate(PAPER, TEMPLATE_LR83, _at_bounds(PAPER, TEMPLATE_LR83), floor=floor)
    assert result.failed == (GateCriterion.MIN_TRADES,)
    rows = {row.criterion: row for row in result.rows}
    assert rows[GateCriterion.MIN_TRADES].bound == D(floor)
    assert rows[GateCriterion.MIN_DAYS].bound == D(21 * DAY_NS)
    assert rows[GateCriterion.MIN_DISTINCT_REGIMES].bound == D(2)


@pytest.mark.parametrize("item", FRACTION_ITEMS)
@pytest.mark.parametrize("edge", [D(0), D(1)], ids=["zero", "one"])
def test_a_fraction_item_accepts_both_ends_of_zero_to_one(item: str, edge: Decimal) -> None:
    """Mutant: FRACTION as an open interval (a bound of 0 or 1 refused as incomplete)."""
    gate = _fraction_gate(item)
    values = _policy(**{_key(gate, item): edge})
    result = _evaluate(gate, values, _at_bounds(gate, TEMPLATE_LR83))
    row = next(row for row in result.rows if row.criterion.value == item)
    assert (row.bound, row.waived) == (edge, False)


@pytest.mark.parametrize("item", ANY_READINGS)
@pytest.mark.parametrize("value", [D("-0.5"), D("1.5")], ids=["negative", "above-one"])
def test_reading_the_ratios_without_a_documented_range_take_any_finite_value(
    item: str, value: Decimal
) -> None:
    """Reading: LR-A9 (wf_degradation_ratio) and no formula in LR 6.2 (param_stability_ratio) fix
    no range, so none is guessed. dsr_min is no longer here: it is a probability (PLAN LE12
    verified the DSR), FRACTION in ``FRACTION_ITEMS`` and refused outside [0, 1].

    Mutant: FRACTION applied to these two ratios (a bound outside [0, 1] refused).
    """
    values = _policy(**{_key(LAB, item): value})
    result = _evaluate(LAB, values, _at_bounds(LAB, TEMPLATE_LR83))
    row = next(row for row in result.rows if row.criterion.value == item)
    assert row.bound == value


# --- guard controls and their mutants (lesson 81) -----------------------------------------------


def _floor_guard_holds() -> bool:
    at = _at_bounds(PAPER, TEMPLATE_LR83, floor=60)
    beyond = _evaluate(PAPER, TEMPLATE_LR83, _beyond(at, "min_trades"), floor=60)
    return beyond.failed == (GateCriterion.MIN_TRADES,)


def _boundary_guard_holds() -> bool:
    at = _at_bounds(PAPER, TEMPLATE_LR83)
    at_ok = _evaluate(PAPER, TEMPLATE_LR83, at).failed == ()
    lower = _evaluate(PAPER, TEMPLATE_LR83, _beyond(at, "min_expectancy_lcb_R")).failed
    upper = _evaluate(PAPER, TEMPLATE_LR83, _beyond(at, "max_drawdown_fraction")).failed
    return (
        at_ok
        and lower == (GateCriterion.MIN_EXPECTANCY_LCB_R,)
        and upper == (GateCriterion.MAX_DRAWDOWN_FRACTION,)
    )


def _waiver_guard_holds() -> bool:
    try:
        _evaluate(PAPER, _policy(**{_key(PAPER, "min_trades"): NOT_REQUIRED}))
    except WaiverRefusedError:
        return True
    return False


def _missing_key_guard_holds() -> bool:
    values = _policy()
    del values[_key(PAPER, "max_unresolved_incidents")]
    try:
        _evaluate(PAPER, values, _at_bounds(PAPER, TEMPLATE_LR83))
    except PromoGateError as error:
        return error.code is GateRefusal.POLICY_INCOMPLETE
    return False


def _reset_guard_holds() -> bool:
    failing = _beyond(_at_bounds(PAPER, TEMPLATE_LR83), "max_drawdown_fraction")
    return _evaluate(PAPER, TEMPLATE_LR83, failing, count=2).persistence_count == 0


def _dwell_guard_holds() -> bool:
    early = GateTiming(now_ns=DWELL["PAPER"] * NS_PER_SECOND - 1, stage_entered_ns=0)
    return _evaluate(PAPER, TEMPLATE_LR83, timing=early).code is GateCode.DWELL_NOT_MET


def _e_value_guard_holds() -> bool:
    at = _at_bounds(PAPER, TEMPLATE_LR83)
    below = _replace(at, "e_value_absolute", D(20) - STEP)
    return _evaluate(PAPER, TEMPLATE_LR83, at).failed == () and _evaluate(
        PAPER, TEMPLATE_LR83, below
    ).failed == (GateCriterion.E_VALUE_ABSOLUTE,)


def _persistence_guard_holds() -> bool:
    return _evaluate(PAPER, TEMPLATE_LR83, count=1).status is GateStatus.HOLD


def _strict_grade(spec: Any, observed: Any, bound: Any) -> Any:
    ok = observed is not None and (observed > bound if spec.at_least else observed < bound)
    outcome = RowOutcome.PASSED if ok else RowOutcome.FAILED
    return promo_criteria.GateCriterionRow(spec.criterion, outcome, observed, bound)


def _no_reset(count: int, *, passed: bool, counted: bool) -> int:
    del passed
    return count + 1 if counted else count


def _lenient_e_row(e_value: Any, alpha: Any) -> Any:
    del e_value
    return promo_criteria.GateCriterionRow(
        GateCriterion.E_VALUE_ABSOLUTE, RowOutcome.PASSED, None, alpha
    )


def _waive_everything(values: Mapping[str, object], key: str, *, waivable: bool) -> Any:
    del waivable
    value = values.get(key)
    if value == NOT_REQUIRED:
        return None
    if type(value) is not Decimal:
        promo_criteria._refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _default_missing(values: Mapping[str, object], key: str, *, waivable: bool) -> Any:
    value = values.get(key, D(0))
    if value == NOT_REQUIRED:
        if waivable:
            return None
        raise WaiverRefusedError(key)
    return value


GUARDS: Final[list[tuple[str, Callable[[], bool], str, object]]] = [
    ("floor", _floor_guard_holds, "_FLOORS", ()),
    ("boundary", _boundary_guard_holds, "_grade", _strict_grade),
    ("waiver", _waiver_guard_holds, "_read", _waive_everything),
    ("missing_key", _missing_key_guard_holds, "_read", _default_missing),
    ("reset", _reset_guard_holds, "advance_persistence", _no_reset),
    ("dwell", _dwell_guard_holds, "_dwell_met", lambda *_: True),
    ("e_value", _e_value_guard_holds, "_e_value_row", _lenient_e_row),
    ("persistence", _persistence_guard_holds, "_gate_policy", None),
]


@pytest.mark.parametrize(("name", "control"), [(g[0], g[1]) for g in GUARDS])
def test_each_guard_control_holds_on_the_real_kernel(
    name: str, control: Callable[[], bool]
) -> None:
    assert control(), name


@pytest.mark.parametrize(("name", "control", "attribute", "mutant"), GUARDS)
def test_each_guard_control_goes_red_under_its_mutant(
    name: str,
    control: Callable[[], bool],
    attribute: str,
    mutant: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if name == "persistence":
        original = promo_criteria._gate_policy

        def one_window(gate: Gate, values: Mapping[str, object]) -> Any:
            policy = original(gate, values)
            return promo_criteria._GatePolicy(
                policy.bounds, policy.alpha, 1, policy.dwell_ns, policy.cooldown_ns
            )

        monkeypatch.setattr(promo_criteria, "_gate_policy", one_window)
    else:
        monkeypatch.setattr(promo_criteria, attribute, mutant)
    assert not control(), name


# The guards of round 3 (review p16 r2, gate-criteria-r2b), each with its own mutant.

_REAL_POST_INIT: Final = GateEvidence.__post_init__
_REAL_IN_DOMAIN: Final = promo_criteria._in_domain


def _lab_copy_guard_holds() -> bool:
    source, evidence = _lab_evidence(D("0.5"))
    source["dsr_min"] = "5"
    return _evaluate(LAB, TEMPLATE_LR83, evidence).failed == (GateCriterion.DSR_MIN,)


def _days_guard_holds() -> bool:
    key = _key(PAPER, "min_days")
    return _refused_naming(_policy(**{key: HUGE_DAYS}), PAPER, key, EARLY)


def _alpha_guard_holds() -> bool:
    key = "promo.ci_level"
    return _refused_naming(_policy(**{key: HUGE_CI}), PAPER, key, EARLY)


def _fraction_guard_holds() -> bool:
    key = _key(LAB, "baseline_p")
    return _refused_naming(_policy(**{key: D(7)}), LAB, key)


def _lab_by_reference(self: GateEvidence) -> None:
    source = self.lab
    _REAL_POST_INIT(self)
    object.__setattr__(self, "lab", source)


def _days_unchecked(days: Decimal, key: str) -> Decimal:
    del key
    return promo_criteria._EXACT.multiply(days, D(DAY_NS))


def _alpha_unchecked(ci_level: Decimal) -> Decimal:
    return promo_criteria._EXACT.subtract(D(1), ci_level)


def _fraction_unbounded(value: Decimal, domain: Any) -> bool:
    if domain is promo_criteria._Domain.FRACTION:
        return value >= 0
    return _REAL_IN_DOMAIN(value, domain)


GUARDS_R3: Final[list[tuple[str, Callable[[], bool], object, str, object]]] = [
    ("lab_copy", _lab_copy_guard_holds, GateEvidence, "__post_init__", _lab_by_reference),
    ("days_exact", _days_guard_holds, promo_criteria, "_days_ns", _days_unchecked),
    ("alpha_exact", _alpha_guard_holds, promo_criteria, "_alpha", _alpha_unchecked),
    ("fraction", _fraction_guard_holds, promo_criteria, "_in_domain", _fraction_unbounded),
]


@pytest.mark.parametrize(("name", "control"), [(g[0], g[1]) for g in GUARDS_R3])
def test_each_r3_guard_control_holds_on_the_real_kernel(
    name: str, control: Callable[[], bool]
) -> None:
    assert control(), name


@pytest.mark.parametrize(("name", "control", "target", "attribute", "mutant"), GUARDS_R3)
def test_each_r3_guard_control_goes_red_under_its_mutant(
    name: str,
    control: Callable[[], bool],
    target: object,
    attribute: str,
    mutant: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(target, attribute, mutant)
    assert not control(), name


# --- review p16 r3 (criteria-stage-r3d): the int64 cap before int(), dsr_min a FRACTION ---------

INT64_MAX: Final = 2**63 - 1  # the int64 nanosecond time domain (as market_models.MAX_INT64)
CAP_S: Final = INT64_MAX // NS_PER_SECOND  # the largest whole second count whose ns fit int64
HUGE_INT: Final = D("1E+999999999")  # int() of it builds a billion-digit integer (review probe)
DWELL_PAPER: Final = "promo.min_dwell_s.PAPER"
COOLDOWN: Final = "promo.cooldown_s.after_demotion"
WINDOWS: Final = "promo.persistence_windows"
INT64_CASES: Final = [
    (PAPER, DWELL_PAPER),
    (Gate.SHADOW_TO_CONTROLLED_LIVE, "promo.min_dwell_s.SHADOW"),
    (Gate.CONTROLLED_LIVE_TO_FULL_LIVE, "promo.min_dwell_s.CONTROLLED_LIVE"),
    (PAPER, COOLDOWN),
    (LAB, COOLDOWN),
    (PAPER, WINDOWS),
    (LAB, WINDOWS),
]


def _just_above(key: str) -> Decimal:
    """The smallest whole value of ``key`` beyond the int64 cap: one window or one second more."""
    return D(INT64_MAX + 1) if key == WINDOWS else D(CAP_S + 1)


def test_the_int64_cap_oracle_is_spelled_from_the_time_domain() -> None:
    assert CAP_S == 9_223_372_036 == 2**63 // 10**9
    assert CAP_S * NS_PER_SECOND <= INT64_MAX < (CAP_S + 1) * NS_PER_SECOND
    assert _just_above(DWELL_PAPER) == D(2**63 // 10**9 + 1)
    assert _just_above(WINDOWS) == D(2**63)


@pytest.mark.parametrize(("gate", "key"), INT64_CASES)
@pytest.mark.parametrize("size", ["1E+999999999", "just-above"])
@pytest.mark.parametrize("timing", [EARLY, AFTER_DWELL], ids=["inside-dwell", "after-dwell"])
def test_a_time_or_count_beyond_int64_is_refused_naming_its_key(
    gate: Gate, key: str, size: str, timing: GateTiming
) -> None:
    """Review probe (p16 r3d MINOR 3): ``int(Decimal('1E+1000000'))`` took 33.5 s on the host and
    1E+999999999 effectively hangs, so the unbounded ``int()`` of ``_gate_policy`` stalled
    instead of refusing. Each key is refused naming itself, inside and after the dwell.

    Mutant: the cap removed (``_int64_unbounded``, GUARDS_R4 ``int64_cap``). Its control runs
    the just-above values only, which that mutant accepts at once, so it never hangs.
    """
    values = _policy(**{key: HUGE_INT if size == "1E+999999999" else _just_above(key)})
    evidence = _at_bounds(gate, TEMPLATE_LR83)
    with pytest.raises(PromoGateError) as caught:
        evaluate_gate(
            gate, values, evidence, timing, min_n_floor=1, persistence_count=0, counted=True
        )
    assert (caught.value.code, caught.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)
    assert type(caught.value) is PromoGateError


@pytest.mark.parametrize("key", [DWELL_PAPER, COOLDOWN])
def test_the_largest_whole_second_count_in_int64_ns_is_accepted_exactly(key: str) -> None:
    """``CAP_S`` seconds is ``CAP_S x NS_PER_SECOND <= 2**63 - 1`` ns: accepted, and the hold
    ends exactly at that many nanoseconds.

    Mutant: the cap one step short (``_int64_one_short``, GUARDS_R4 ``int64_cap_boundary``).
    """
    values = _policy(**{key: D(CAP_S)})
    end = CAP_S * NS_PER_SECOND
    demoted = 0 if key == COOLDOWN else None
    exact = GateTiming(now_ns=end, stage_entered_ns=0, last_demotion_ns=demoted)
    early = GateTiming(now_ns=end - 1, stage_entered_ns=0, last_demotion_ns=demoted)
    assert _evaluate(PAPER, values, timing=exact).code is GateCode.PERSISTENCE_PENDING
    assert _evaluate(PAPER, values, timing=early).code is GateCode.DWELL_NOT_MET


def test_the_largest_int64_persistence_window_count_is_accepted() -> None:
    """Mutant: the cap one step short (``_int64_one_short``, 2**63 - 1 windows refused)."""
    values = _policy(**{WINDOWS: D(INT64_MAX)})
    pending = _evaluate(PAPER, values, count=INT64_MAX - 2)
    assert (pending.status, pending.persistence_count) == (GateStatus.HOLD, INT64_MAX - 1)
    reached = _evaluate(PAPER, values, count=INT64_MAX - 1)
    assert (reached.status, reached.persistence_count) == (GateStatus.PASSED, INT64_MAX)


_REAL_REQUIRE_SPECS: Final = promo_criteria._REQUIRE_SPECS
_DSR_ANY_SPECS: Final = tuple(
    replace(spec, domain=promo_criteria._Domain.ANY)
    if spec.criterion is GateCriterion.DSR_MIN
    else spec
    for spec in _REAL_REQUIRE_SPECS
)


def _dsr_fraction_guard_holds() -> bool:
    key = _key(LAB, "dsr_min")
    return all(
        _refused_naming(_policy(**{key: value}), LAB, key) for value in (D("-0.5"), D("1.5"))
    )


def _int64_guard_holds() -> bool:
    return all(
        _refused_naming(_policy(**{key: _just_above(key)}), PAPER, key, EARLY)
        for key in (DWELL_PAPER, COOLDOWN, WINDOWS)
    )


def _int64_boundary_holds() -> bool:
    exact = GateTiming(now_ns=CAP_S * NS_PER_SECOND, stage_entered_ns=0)
    try:
        dwell = _evaluate(PAPER, _policy(**{DWELL_PAPER: D(CAP_S)}), timing=exact)
        windows = _evaluate(PAPER, _policy(**{WINDOWS: D(INT64_MAX)}), count=INT64_MAX - 1)
    except PromoGateError:
        return False
    return dwell.code is GateCode.PERSISTENCE_PENDING and windows.status is GateStatus.PASSED


def _int64_unbounded(value: Decimal, scale: int, key: str) -> int:
    del key
    return int(value) * scale


def _int64_one_short(value: Decimal, scale: int, key: str) -> int:
    if value >= D(INT64_MAX // scale):
        promo_criteria._refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return int(value) * scale


GUARDS_R4: Final[list[tuple[str, Callable[[], bool], object, str, object]]] = [
    ("dsr_any", _dsr_fraction_guard_holds, promo_criteria, "_REQUIRE_SPECS", _DSR_ANY_SPECS),
    ("int64_cap", _int64_guard_holds, promo_criteria, "_int64", _int64_unbounded),
    ("int64_cap_boundary", _int64_boundary_holds, promo_criteria, "_int64", _int64_one_short),
]


def test_the_dsr_any_mutant_differs_from_the_real_specs_in_dsr_min_only() -> None:
    changed = [
        (real.criterion, real.domain, mutant.domain)
        for real, mutant in zip(_REAL_REQUIRE_SPECS, _DSR_ANY_SPECS, strict=True)
        if real != mutant
    ]
    assert changed == [
        (GateCriterion.DSR_MIN, promo_criteria._Domain.FRACTION, promo_criteria._Domain.ANY)
    ]


@pytest.mark.parametrize(("name", "control"), [(g[0], g[1]) for g in GUARDS_R4])
def test_each_r4_guard_control_holds_on_the_real_kernel(
    name: str, control: Callable[[], bool]
) -> None:
    assert control(), name


@pytest.mark.parametrize(("name", "control", "target", "attribute", "mutant"), GUARDS_R4)
def test_each_r4_guard_control_goes_red_under_its_mutant(
    name: str,
    control: Callable[[], bool],
    target: object,
    attribute: str,
    mutant: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(target, attribute, mutant)
    assert not control(), name


# --- static scan --------------------------------------------------------------------------------

MODULE: Final = Path(promo_criteria.__file__)
ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "types",
        "typing",
        "trader_domain.promo_gate",
    }
)
FORBIDDEN_NAMES: Final = frozenset({"float", "math", "random", "uuid", "time", "datetime", "open"})


def _static_findings(source: str) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            findings += [f"import {alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                findings.append(f"from {'.' * node.level}{node.module or ''}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            findings.append(f"name {node.id}")
        elif isinstance(node, ast.Constant) and type(node.value) is float:
            findings.append("float literal")
        elif isinstance(node, ast.ClassDef) and node.name in LATER_PHASE_CLASSES:
            findings.append(f"class {node.name}")
    if "noqa" in source or "type: ignore" in source:
        findings.append("suppression")
    return sorted(findings)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import time\n", ["import time"]),
        ("from datetime import datetime\n", ["from datetime"]),
        ("from trader.config import keys\n", ["from trader.config"]),
        ("from trader_domain.clock import Clock\n", ["from trader_domain.clock"]),
        ("from . import promo_gate\n", ["from ."]),
        ("x = 0.5\n", ["float literal"]),
        ("x = open('f')\n", ["name open"]),
        ("class Promo:\n    pass\n", ["class Promo"]),
        ("x = 1  # type: ignore\n", ["suppression"]),
        ("from trader_domain.promo_gate import RowOutcome\n", []),
    ],
)
def test_the_static_scan_finds_each_planted_breach(source: str, expected: list[str]) -> None:
    assert _static_findings(source) == expected


def test_the_module_is_pure_standard_library_decimal_code() -> None:
    assert (MODULE.parent.name, MODULE.name) == ("trader_domain", "promo_criteria.py")
    source = MODULE.read_text(encoding="utf-8")
    assert "def evaluate_gate(" in source
    assert _static_findings(source) == []
