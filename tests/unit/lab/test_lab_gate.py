"""BT13 LAB_to_PAPER gate: boundary goldens, refusals and in-memory source mutants.

Every control runs the gate on a concrete report and compares the actual verdict and reason
codes with literals. Each control is also run against mutants of the gate's own source text
(compiled in memory, never written to disk) and must turn RED for every one of them.
"""

import ast
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.lab import make_context
from trader_domain import lab_gate
from trader_domain.lab_records import ReportMetric, ReportRecord
from trader_domain.lab_vocab import LabLabel, ResultContext
from trader_domain.risk_intent import RiskBook

D = Decimal
STEP = D("1e-12")
SOURCE = Path(lab_gate.__file__).read_text(encoding="utf-8")
ABSENT = object()
TRADES = "record.trade_count"
PASS: tuple[str, tuple[str, ...]] = ("PASS", ())

# PLAN BT13 proposed key values, repeated here as test literals (the product holds no default).
PROMO: dict[str, Any] = {
    "min_trades": 200,
    "min_n_eff": 150,
    "min_days": 365,
    "min_regimes": 3,
    "min_symbols": 5,
    "min_symbols_small_family": 3,
    "oos_lcb_min_r": D(0),
    "wf_positive_fraction": D("0.6"),
    "wf_degradation": D("0.5"),
    "param_stability": D("0.6"),
    "dsr_family": D("0.95"),
    "dsr_global": D("0.50"),
    "pbo_max": D("0.20"),
    "mc_dd_p95_max": D("0.30"),
    "mc_p_mean_le0_max": D("0.10"),
    "baseline_p_max": D("0.05"),
    "concentration_symbol": D("0.20"),
    "concentration_day": D("0.25"),
    "concentration_regime": D("0.60"),
    "year_positive_fraction": D("0.6"),
    "gross_over_stress_cost_min": D("1.5"),
}
USER_LIMIT = D("0.10")

STRESS_GOOD: dict[str, Decimal] = {
    "oos_lcb_r_1x": D("0.05"),
    "oos_lcb_r_2x": D("0.01"),
    "wf_positive_fraction": D("0.7"),
    "wf_degradation": D("0.6"),
    "param_stability": D("0.7"),
    "dsr_family": D("0.97"),
    "dsr_global": D("0.6"),
    "pbo": D("0.1"),
    "mc_dd_p95_fraction": D("0.05"),
    "mc_p_mean_le0": D("0.05"),
    "baseline_p": D("0.01"),
    "concentration_symbol": D("0.1"),
    "concentration_day": D("0.1"),
    "concentration_regime": D("0.4"),
    "year_positive_fraction": D("0.8"),
    "gross_over_cost": D(2),
}
GOOD: dict[str, Decimal] = {
    "evidence.hypothetical_only_rows": D(0),
    "evidence.model_version_sets": D(1),
    "integrity.leakage_flags": D(0),
    "integrity.locked_test_passed": D(1),
    "sample.n_eff": D(180),
    "sample.days": D(400),
    "sample.regimes": D(4),
    "sample.symbols": D(6),
    "sample.small_family": D(0),
    **{f"stress.{name}": value for name, value in STRESS_GOOD.items()},
    **{f"base.{name}": value for name, value in STRESS_GOOD.items()},
    "display.expectancy_r": D("-9"),
}


def make_report(
    changes: dict[str, Any] | None = None,
    *,
    trades: int = 250,
    context: ResultContext | None = None,
) -> ReportRecord:
    values: dict[str, Any] = {**GOOD, **(changes or {})}
    return ReportRecord(
        experiment_ref="exp-synthetic",
        trial_ref="trial-0001",
        sequence=0,
        context=make_context() if context is None else context,
        trade_count=trades,
        metrics=tuple(
            ReportMetric(name=name, value=values[name])
            for name in sorted(values)
            if values[name] is not ABSENT
        ),
    )


def run(
    gate: Any,
    changes: dict[str, Any] | None = None,
    *,
    trades: int = 250,
    promo: dict[str, Any] | None = None,
    limit: Decimal | None = USER_LIMIT,
    context: ResultContext | None = None,
) -> Any:
    return gate.evaluate(
        make_report(changes, trades=trades, context=context),
        gate.LabPromoValues(**{**PROMO, **(promo or {})}),
        gate.LabGateLimits(max_drawdown_fraction=limit),
    )


def judge(gate: Any, changes: dict[str, Any] | None = None, **options: Any) -> Any:
    result = run(gate, changes, **options)
    return result.verdict.value, tuple(reason.value for reason in result.reasons)


def with_value(gate: Any, subject: str, value: Decimal, extra: dict[str, Any]) -> Any:
    if subject == TRADES:
        return judge(gate, extra, trades=int(value))
    return judge(gate, {**extra, subject: value})


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str, count: int = 1) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != count:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


def _drop(*subjects: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        tree = ast.parse(source)
        table = next(
            node
            for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "CLAUSES"
        )
        if not isinstance(table.value, ast.Tuple):
            raise TypeError("CLAUSES is one literal tuple")
        kept = [
            element
            for element in table.value.elts
            if not (isinstance(element, ast.Call) and ast.unparse(element.args[0]) in subjects)
        ]
        if len(kept) != len(table.value.elts) - len(subjects):
            raise LookupError(f"clauses {subjects} are not each present once")
        table.value.elts = kept
        return ast.unparse(tree)

    return apply


MISSING_YIELD = "yield _finding(_R.METRIC_MISSING, clause.subject, _O.INSUFFICIENT)"
FAMILY_MISSING_YIELD = "yield _finding(_R.METRIC_MISSING, _M.SMALL_FAMILY, _O.INSUFFICIENT)"
MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    "op:ge": _swap("return value >= bound", "return value > bound"),
    "op:le": _swap("return value <= bound", "return value < bound"),
    "op:eq": _swap("return value == bound", "return True"),
    "reads-base": _swap('"stress.', '"base.', count=len(STRESS_GOOD)),
    "concentrated-promotes": _drop(
        "_M.CONCENTRATION_SYMBOL", "_M.CONCENTRATION_DAY", "_M.CONCENTRATION_REGIME"
    ),
    "c13:key-only": _swap("min(value, limit)", "value"),
    "c13:limit-only": _swap("min(value, limit)", "limit"),
    "c13:max": _swap("min(value, limit)", "max(value, limit)"),
    "policy:promo-default": _swap("if getattr(promo, field) is None:", "if False:"),
    "policy:limit-default": _swap("if limits.max_drawdown_fraction is None:", "if False:"),
    "missing-metric-passes": _swap(MISSING_YIELD, "return"),
    "missing-family-passes": _swap(FAMILY_MISSING_YIELD, "return"),
    "thin-is-fail": _swap("return LabGateVerdict.INSUFFICIENT_DATA", "return LabGateVerdict.FAIL"),
    "failed-outranks-thin": _swap(
        "if LabGateOutcome.REFUSED in outcomes:",
        "if LabGateOutcome.REFUSED in outcomes or LabGateOutcome.FAILED in outcomes:",
    ),
    "any-book": _swap("if report.context.book is not RiskBook.BACKTEST:", "if False:"),
    "forward-only-admitted": _swap(
        "if LabLabel.FORWARD_ONLY in report.context.labels:", "if False:"
    ),
    "domain-unchecked": _swap("elif not _in_domain(clause.domain, value):", "elif False:"),
    "family-unchecked": _swap("elif small not in {_ZERO, _ONE}:", "elif False:"),
    "family-swapped": _swap("if small == _ONE:", "if small == _ZERO:"),
}


@cache
def mutant(name: str) -> ModuleType:
    """The gate's source with one mutation, compiled in memory under a private module name."""
    transform = _drop(name.removeprefix("drop:")) if name.startswith("drop:") else MUTANTS[name]
    module_name = "lab_gate_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(compile(transform(SOURCE), lab_gate.__file__, "exec"), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[..., None], names: tuple[str, ...], *args: Any) -> None:
    """Every named mutant turns the control RED; the unmutated copy keeps it GREEN."""
    control(mutant("identity"), *args)
    for name in names:
        module = mutant(name)
        with pytest.raises(AssertionError):
            control(module, *args)


# --------------------------------------------------------------------------- boundaries


@dataclass(frozen=True)
class Boundary:
    name: str
    clause: str
    subject: str
    op: str
    at: Decimal
    bad: Decimal
    verdict: str
    reason: str
    extra: dict[str, Any] = field(default_factory=dict)
    more_mutants: tuple[str, ...] = ()


def _thin(name: str, clause: str, subject: str, at: int, reason: str, **more: Any) -> Boundary:
    return Boundary(
        name, clause, subject, "ge", D(at), D(at) - 1, "INSUFFICIENT_DATA", reason, **more
    )


def _floor(name: str, clause: str, metric: str, at: str, reason: str) -> Boundary:
    return Boundary(name, clause, f"stress.{metric}", "ge", D(at), D(at) - STEP, "FAIL", reason)


def _cap(name: str, clause: str, metric: str, at: str, reason: str, **more: Any) -> Boundary:
    return Boundary(
        name, clause, f"stress.{metric}", "le", D(at), D(at) + STEP, "FAIL", reason, **more
    )


def _flag(name: str, clause: str, subject: str, at: int, bad: int, reason: str) -> Boundary:
    return Boundary(name, clause, subject, "eq", D(at), D(bad), "FAIL", reason)


BOUNDARIES = (
    _thin("min_trades", "TRADE_COUNT", TRADES, 200, "LAB.TRADES_BELOW_MIN"),
    Boundary(
        "min_n_eff",
        "_M.N_EFF",
        "sample.n_eff",
        "ge",
        D(150),
        D(150) - STEP,
        "INSUFFICIENT_DATA",
        "LAB.N_EFF_BELOW_MIN",
    ),
    _thin("min_days", "_M.DAYS", "sample.days", 365, "LAB.DAYS_BELOW_MIN"),
    _thin("min_regimes", "_M.REGIMES", "sample.regimes", 3, "LAB.REGIMES_BELOW_MIN"),
    _thin(
        "min_symbols",
        "_M.SYMBOLS",
        "sample.symbols",
        5,
        "LAB.SYMBOLS_BELOW_MIN",
        more_mutants=("family-swapped",),
    ),
    _thin(
        "min_symbols_small_family",
        "_M.SYMBOLS",
        "sample.symbols",
        3,
        "LAB.SYMBOLS_BELOW_MIN",
        extra={"sample.small_family": D(1)},
        more_mutants=("family-swapped",),
    ),
    _floor("oos_lcb_1x", "_M.OOS_LCB_R_1X", "oos_lcb_r_1x", "0", "LAB.OOS_LCB_1X_BELOW_MIN"),
    _floor("oos_lcb_2x", "_M.OOS_LCB_R_2X", "oos_lcb_r_2x", "0", "LAB.OOS_LCB_2X_BELOW_MIN"),
    _floor(
        "wf_positive_fraction",
        "_M.WF_POSITIVE_FRACTION",
        "wf_positive_fraction",
        "0.6",
        "LAB.WF_POSITIVE_FRACTION_LOW",
    ),
    _floor("wf_degradation", "_M.WF_DEGRADATION", "wf_degradation", "0.5", "LAB.WF_DEGRADED"),
    _floor("param_stability", "_M.PARAM_STABILITY", "param_stability", "0.6", "LAB.PARAM_UNSTABLE"),
    _floor("dsr_family", "_M.DSR_FAMILY", "dsr_family", "0.95", "LAB.DSR_FAMILY_LOW"),
    _floor("dsr_global", "_M.DSR_GLOBAL", "dsr_global", "0.50", "LAB.DSR_GLOBAL_LOW"),
    _cap("pbo_max", "_M.PBO", "pbo", "0.20", "LAB.PBO_HIGH"),
    _cap(
        "mc_dd_p95_user_limit",
        "_M.MC_DD_P95",
        "mc_dd_p95_fraction",
        "0.10",
        "LAB.MC_DRAWDOWN_HIGH",
        more_mutants=("c13:key-only", "c13:max"),
    ),
    _cap("mc_p_mean_le0", "_M.MC_P_MEAN_LE0", "mc_p_mean_le0", "0.10", "LAB.MC_NONPOSITIVE_MEAN"),
    _cap("baseline_p", "_M.BASELINE_P", "baseline_p", "0.05", "LAB.BASELINE_NOT_BEATEN"),
    _cap(
        "concentration_symbol",
        "_M.CONCENTRATION_SYMBOL",
        "concentration_symbol",
        "0.20",
        "LAB.CONCENTRATED_SYMBOL",
        more_mutants=("concentrated-promotes",),
    ),
    _cap(
        "concentration_day",
        "_M.CONCENTRATION_DAY",
        "concentration_day",
        "0.25",
        "LAB.CONCENTRATED_DAY",
        more_mutants=("concentrated-promotes",),
    ),
    _cap(
        "concentration_regime",
        "_M.CONCENTRATION_REGIME",
        "concentration_regime",
        "0.60",
        "LAB.CONCENTRATED_REGIME",
        more_mutants=("concentrated-promotes",),
    ),
    _floor(
        "year_positive_fraction",
        "_M.YEAR_POSITIVE_FRACTION",
        "year_positive_fraction",
        "0.6",
        "LAB.YEARS_NOT_POSITIVE",
    ),
    _floor(
        "gross_over_stress_cost",
        "_M.GROSS_OVER_COST",
        "gross_over_cost",
        "1.5",
        "LAB.COST_MARGIN_THIN",
    ),
    _flag(
        "hypothetical_rows_pooled",
        "_M.HYPOTHETICAL_ONLY_ROWS",
        "evidence.hypothetical_only_rows",
        0,
        1,
        "LAB.HYPOTHETICAL_POOLED",
    ),
    _flag(
        "model_versions_pooled",
        "_M.MODEL_VERSION_SETS",
        "evidence.model_version_sets",
        1,
        2,
        "LAB.MODEL_VERSIONS_POOLED",
    ),
    _flag(
        "leakage_flags", "_M.LEAKAGE_FLAGS", "integrity.leakage_flags", 0, 1, "LAB.LEAKAGE_FLAGGED"
    ),
    _flag(
        "locked_test",
        "_M.LOCKED_TEST_PASSED",
        "integrity.locked_test_passed",
        1,
        0,
        "LAB.LOCKED_TEST_NOT_PASSED",
    ),
)
BOUNDARY_IDS = [case.name for case in BOUNDARIES]


def control_boundary(gate: Any, case: Boundary) -> None:
    assert with_value(gate, case.subject, case.at, case.extra) == PASS
    assert with_value(gate, case.subject, case.bad, case.extra) == (case.verdict, (case.reason,))


@pytest.mark.parametrize("case", BOUNDARIES, ids=BOUNDARY_IDS)
def test_boundary_exactly_at_passes_and_one_step_past_does_not(case: Boundary) -> None:
    control_boundary(lab_gate, case)


@pytest.mark.parametrize("case", BOUNDARIES, ids=BOUNDARY_IDS)
def test_boundary_control_kills_its_dropped_clause_and_comparator_mutants(case: Boundary) -> None:
    killed(control_boundary, (f"drop:{case.clause}", f"op:{case.op}", *case.more_mutants), case)


def test_boundary_table_covers_every_clause_and_every_promo_key() -> None:
    subjects = {clause.subject for clause in lab_gate.CLAUSES}
    assert {case.subject for case in BOUNDARIES} == subjects
    assert len(lab_gate.CLAUSES) == len(subjects) == 25
    fields = {clause.bound for clause in lab_gate.CLAUSES if isinstance(clause.bound, str)}
    assert fields | {"min_symbols_small_family"} == set(PROMO)
    assert set(lab_gate.LabPromoValues.model_fields) == set(PROMO)
    consumed = {subject for subject in subjects if subject != TRADES} | {"sample.small_family"}
    assert consumed == {metric.value for metric in lab_gate.LabGateMetric}


def test_good_report_passes_with_no_reason_and_reports_the_c13_bound() -> None:
    result = run(lab_gate)
    assert result.verdict is lab_gate.LabGateVerdict.PASS
    assert result.reasons == ()
    assert result.findings == ()
    assert result.drawdown_bound == D("0.10")
    assert lab_gate.LabGateResult.from_bytes(result.canonical_bytes()) == result


# --------------------------------------------------------------------------- BT13 mutations


def control_stress_not_base(gate: Any) -> None:
    base_good_stress_bad = {"stress.oos_lcb_r_1x": D("-0.01"), "base.oos_lcb_r_1x": D("0.5")}
    assert judge(gate, base_good_stress_bad) == ("FAIL", ("LAB.OOS_LCB_1X_BELOW_MIN",))
    base_bad_stress_good = {"base.oos_lcb_r_1x": D(-1), "base.dsr_global": D(0), "base.pbo": D(1)}
    assert judge(gate, base_bad_stress_good) == PASS


def test_gate_reads_stress_metrics_never_base() -> None:
    control_stress_not_base(lab_gate)
    killed(control_stress_not_base, ("reads-base",))


def control_concentrated_cannot_pass(gate: Any) -> None:
    concentrated = {
        "stress.concentration_symbol": D("0.21"),
        "stress.concentration_day": D("0.26"),
        "stress.concentration_regime": D("0.61"),
    }
    expected = ("LAB.CONCENTRATED_SYMBOL", "LAB.CONCENTRATED_DAY", "LAB.CONCENTRATED_REGIME")
    assert judge(gate, concentrated) == ("FAIL", expected)


def test_concentrated_report_cannot_pass() -> None:
    control_concentrated_cannot_pass(lab_gate)
    killed(control_concentrated_cannot_pass, ("concentrated-promotes",))


def control_dsr_global_is_its_own_clause(gate: Any) -> None:
    family_only = {"stress.dsr_family": D("0.999"), "stress.dsr_global": D("0.49")}
    assert judge(gate, family_only) == ("FAIL", ("LAB.DSR_GLOBAL_LOW",))


def test_dsr_family_alone_does_not_satisfy_the_dsr_global_clause() -> None:
    control_dsr_global_is_its_own_clause(lab_gate)
    killed(control_dsr_global_is_its_own_clause, ("drop:_M.DSR_GLOBAL",))


def control_hypothetical_and_pooled_refused(gate: Any) -> None:
    thin_and_pooled = {"evidence.hypothetical_only_rows": D(40), "sample.n_eff": D(10)}
    expected = ("LAB.HYPOTHETICAL_POOLED", "LAB.N_EFF_BELOW_MIN")
    assert judge(gate, thin_and_pooled) == ("FAIL", expected)
    assert judge(gate, {"evidence.model_version_sets": D(3)}) == (
        "FAIL",
        ("LAB.MODEL_VERSIONS_POOLED",),
    )


def test_hypothetical_only_or_pooled_version_evidence_is_refused() -> None:
    control_hypothetical_and_pooled_refused(lab_gate)
    killed(
        control_hypothetical_and_pooled_refused,
        ("drop:_M.HYPOTHETICAL_ONLY_ROWS", "drop:_M.MODEL_VERSION_SETS"),
    )


def control_context(gate: Any) -> None:
    paper = make_context().model_copy(update={"book": RiskBook.PAPER})
    assert judge(gate, context=paper) == ("FAIL", ("LAB.EVIDENCE_NOT_BACKTEST",))
    simulation = make_context().model_copy(update={"book": RiskBook.SIMULATION})
    assert judge(gate, context=simulation) == ("FAIL", ("LAB.EVIDENCE_NOT_BACKTEST",))


def control_forward_only(gate: Any) -> None:
    labels = (LabLabel.ESTIMATE, LabLabel.FORWARD_ONLY)
    forward = make_context().model_copy(update={"labels": labels})
    assert judge(gate, context=forward) == ("FAIL", ("LAB.FORWARD_ONLY_ROUTE",))


def test_only_a_backtest_report_outside_the_forward_route_is_lab_evidence() -> None:
    control_context(lab_gate)
    control_forward_only(lab_gate)
    killed(control_context, ("any-book",))
    killed(control_forward_only, ("forward-only-admitted",))


# --------------------------------------------------------------------------- policy and C13


def control_missing_promo_key(gate: Any, key: str) -> None:
    result = run(gate, promo={key: None})
    spelled = "oos_lcb_min_R" if key == "oos_lcb_min_r" else key
    assert result.verdict.value == "FAIL"
    assert tuple(reason.value for reason in result.reasons) == ("SYS.POLICY_INCOMPLETE",)
    assert [(finding.subject, finding.outcome.value) for finding in result.findings] == [
        (f"promo.lab.{spelled}", "REFUSED")
    ]


@pytest.mark.parametrize("key", sorted(PROMO))
def test_missing_promo_value_is_policy_incomplete_never_a_default(key: str) -> None:
    control_missing_promo_key(lab_gate, key)
    killed(control_missing_promo_key, ("policy:promo-default",), key)


def control_missing_user_limit(gate: Any) -> None:
    result = run(gate, limit=None)
    assert (result.verdict.value, [reason.value for reason in result.reasons]) == (
        "FAIL",
        ["SYS.POLICY_INCOMPLETE"],
    )
    assert [finding.subject for finding in result.findings] == ["risk.limits.max_drawdown_fraction"]
    assert result.drawdown_bound is None


def test_missing_user_drawdown_limit_is_policy_incomplete() -> None:
    control_missing_user_limit(lab_gate)
    killed(control_missing_user_limit, ("policy:limit-default",))


def test_promo_and_limit_values_are_explicit_typed_arguments() -> None:
    with pytest.raises(ValidationError):
        lab_gate.LabPromoValues(**{key: value for key, value in PROMO.items() if key != "pbo_max"})
    for bad in ({"pbo_max": 0.2}, {"min_trades": True}, {"min_trades": 0}, {"dsr_global": D(2)}):
        with pytest.raises(ValidationError):
            lab_gate.LabPromoValues(**{**PROMO, **bad})
    with pytest.raises(ValidationError):
        lab_gate.LabGateLimits()  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        lab_gate.LabGateLimits(max_drawdown_fraction=D(0))
    with pytest.raises(TypeError, match="exact typed"):
        lab_gate.evaluate(
            make_report(),
            PROMO,  # type: ignore[arg-type]
            lab_gate.LabGateLimits(max_drawdown_fraction=USER_LIMIT),
        )


def control_c13_tighter_user_limit(gate: Any) -> None:
    at_limit = {"stress.mc_dd_p95_fraction": D("0.10")}
    past_limit = {"stress.mc_dd_p95_fraction": D("0.10") + STEP}
    assert run(gate).drawdown_bound == D("0.10")
    assert judge(gate, at_limit) == PASS
    assert judge(gate, past_limit) == ("FAIL", ("LAB.MC_DRAWDOWN_HIGH",))


def control_c13_tighter_key(gate: Any) -> None:
    at_key = {"stress.mc_dd_p95_fraction": D("0.30")}
    past_key = {"stress.mc_dd_p95_fraction": D("0.30") + STEP}
    assert run(gate, limit=D("0.5")).drawdown_bound == D("0.30")
    assert judge(gate, at_key, limit=D("0.5")) == PASS
    assert judge(gate, past_key, limit=D("0.5")) == ("FAIL", ("LAB.MC_DRAWDOWN_HIGH",))


def test_c13_drawdown_bound_is_the_tighter_of_key_and_user_limit() -> None:
    control_c13_tighter_user_limit(lab_gate)
    control_c13_tighter_key(lab_gate)
    killed(control_c13_tighter_user_limit, ("c13:key-only", "c13:max", "drop:_M.MC_DD_P95"))
    killed(control_c13_tighter_key, ("c13:limit-only", "c13:max", "drop:_M.MC_DD_P95"))


# --------------------------------------------------------------------------- insufficient data

GATE_METRICS = sorted(name for name in GOOD if not name.startswith(("base.", "display.")))


def control_missing_metric(gate: Any, name: str, value: Any) -> None:
    result = run(gate, {name: value})
    assert result.verdict.value == "INSUFFICIENT_DATA"
    assert [(finding.reason.value, finding.subject) for finding in result.findings] == [
        ("LAB.METRIC_MISSING", name)
    ]


@pytest.mark.parametrize("name", GATE_METRICS)
@pytest.mark.parametrize("value", [None, ABSENT], ids=["null", "absent"])
def test_missing_or_null_metric_is_insufficient_data_not_fail_or_pass(
    name: str, value: Any
) -> None:
    control_missing_metric(lab_gate, name, value)
    family = name == "sample.small_family"
    names = ("missing-family-passes",) if family else ("missing-metric-passes",)
    killed(control_missing_metric, (*names, "thin-is-fail"), name, value)


def test_gate_metric_fixture_is_the_whole_closed_name_table() -> None:
    assert sorted(metric.value for metric in lab_gate.LabGateMetric) == GATE_METRICS


def control_precedence(gate: Any) -> None:
    thin_and_failing = {"sample.days": D(30), "stress.dsr_family": D("0.5")}
    expected = ("LAB.DAYS_BELOW_MIN", "LAB.DSR_FAMILY_LOW")
    assert judge(gate, thin_and_failing) == ("INSUFFICIENT_DATA", expected)
    refused_and_thin = {"integrity.leakage_flags": D(2), "sample.days": D(30)}
    assert judge(gate, refused_and_thin) == (
        "FAIL",
        ("LAB.LEAKAGE_FLAGGED", "LAB.DAYS_BELOW_MIN"),
    )
    assert judge(gate, {"stress.pbo": D("0.9")}, trades=0) == (
        "INSUFFICIENT_DATA",
        ("LAB.TRADES_BELOW_MIN", "LAB.PBO_HIGH"),
    )


def test_thin_sample_is_insufficient_data_even_beside_a_failed_quality_clause() -> None:
    control_precedence(lab_gate)
    killed(control_precedence, ("thin-is-fail", "failed-outranks-thin"))


def control_malformed_metric(gate: Any) -> None:
    for name, value in (
        ("stress.pbo", D("-0.1")),
        ("stress.dsr_global", D("1.5")),
        ("stress.mc_dd_p95_fraction", D(-1)),
        ("integrity.leakage_flags", D(-1)),
    ):
        result = run(gate, {name: value})
        assert (result.verdict.value, [reason.value for reason in result.reasons]) == (
            "FAIL",
            ["LAB.METRIC_MALFORMED"],
        )
        assert [finding.subject for finding in result.findings] == [name]


def control_malformed_family(gate: Any) -> None:
    result = run(gate, {"sample.small_family": D(2), "sample.symbols": D(1)})
    assert result.verdict.value == "FAIL"
    assert [(finding.reason.value, finding.subject) for finding in result.findings] == [
        ("LAB.METRIC_MALFORMED", "sample.small_family")
    ]


def test_out_of_domain_metric_is_refused_instead_of_passing_a_threshold() -> None:
    control_malformed_metric(lab_gate)
    control_malformed_family(lab_gate)
    killed(control_malformed_metric, ("domain-unchecked",))
    killed(control_malformed_family, ("family-unchecked",))


# --------------------------------------------------------------------------- shape and purity


def test_reasons_follow_clause_order_once_each_and_result_refuses_a_forged_verdict() -> None:
    result = run(
        lab_gate,
        {"stress.gross_over_cost": D(1), "stress.oos_lcb_r_2x": D(-1), "stress.pbo": D("0.5")},
        promo={"dsr_family": None, "min_days": None},
    )
    assert [reason.value for reason in result.reasons] == [
        "SYS.POLICY_INCOMPLETE",
        "LAB.OOS_LCB_2X_BELOW_MIN",
        "LAB.PBO_HIGH",
        "LAB.COST_MARGIN_THIN",
    ]
    assert [finding.subject for finding in result.findings[:2]] == [
        "promo.lab.min_days",
        "promo.lab.dsr_family",
    ]
    forged = {**result.model_dump(), "verdict": lab_gate.LabGateVerdict.PASS}
    with pytest.raises(ValidationError, match="exactly those of its findings"):
        lab_gate.LabGateResult.model_validate(forged)


def test_ambient_decimal_context_cannot_move_a_boundary() -> None:
    at = {"stress.dsr_family": D("0.95"), "stress.mc_dd_p95_fraction": D("0.10")}
    below = {"stress.dsr_family": D("0.95") - STEP}
    with localcontext() as context:
        context.prec = 2
        assert judge(lab_gate, at) == PASS
        assert judge(lab_gate, below) == ("FAIL", ("LAB.DSR_FAMILY_LOW",))
        assert run(lab_gate).drawdown_bound == D("0.10")


def test_gate_module_stays_pure_l0() -> None:
    imported: set[str] = set()
    for node in ast.walk(ast.parse(SOURCE)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported.add(node.module)
    assert imported == {
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "typing",
        "pydantic",
        "trader_domain.lab_records",
        "trader_domain.lab_vocab",
        "trader_domain.learn_stats",
        "trader_domain.risk_intent",
    }
    calls = {
        node.func.id
        for node in ast.walk(ast.parse(SOURCE))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"open", "float", "print", "input", "hash", "id", "round"}


def test_every_registered_mutant_changes_the_source() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name
