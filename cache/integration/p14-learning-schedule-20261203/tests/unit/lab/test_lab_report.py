"""BT13 L0 report metrics and the ReportRecord builder, judged end to end by ``lab_gate``.

Every control builds a concrete report (or calls one kernel on concrete values) and compares the
actual output with literals derived by hand in the comments. Each control also runs against
in-memory mutants of the builder's own source (compiled, never written to disk) and must turn RED
for every one of them (lessons 46 and 81). The BT13 slice mutants and the test that kills each:

* concentration over the net total: test_concentration_is_a_share_of_the_positive_contribution;
* BASE read instead of STRESS: test_stress_metrics_read_stress_net_r_never_base;
* HYPOTHETICAL rows pooled: test_hypothetical_row_is_counted_and_the_gate_refuses_it;
* a year with n_eff < 30 counted: test_year_share_counts_only_years_with_n_eff_at_least_30;
* a renamed metric: test_planted_clean_set_passes_the_gate_with_every_gate_name.

Fixture days count from 2024-01-01 UTC (day 19723 since 1970-01-01). The planted set has 30
rounds of six symbol pairs; a pair is two episodes of one symbol on one day, STRESS net R 0.3 and
then 0.1, so every round (one cluster) holds the same values: the residual sum of each cluster is
zero, the design effect is 1, the lag-1 residuals alternate (HAC factor 1) and n_eff is the
episode count. Rounds 0-14 fall in 2024 and rounds 15-29 in 2025.
"""

import ast
import sys
from collections.abc import Callable
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.unit.lab import HASH_A, make_context, make_job
from trader_domain import lab_gate, lab_report
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_table import Tercile
from trader_domain.lab_records import ReportRecord
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.lab_stats import CandidateBlocks
from trader_domain.learn_stats import OUTPUT_QUANTUM
from trader_domain.venues import InstrumentKey

D = Decimal
SOURCE = Path(lab_report.__file__).read_text(encoding="utf-8")
DAY_NS = 86_400_000_000_000
HOUR_NS = 3_600_000_000_000
START_DAY = 19_723
WINDOW = TimeWindow(start_ns=START_DAY * DAY_NS, end_ns=(START_DAY + 731) * DAY_NS)
COST = D("0.1")
BASE_SAVING = D("0.05")
ZERO = D(0)
MODELS = make_context().models.digest()
SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "ADAUSDT")
PLANTED_REGIMES = (RegimeBucket.UP_NORMAL, RegimeBucket.RANGE_NORMAL, RegimeBucket.DOWN_NORMAL)
PLANTED_TERCILES = (Tercile.HIGH, Tercile.HIGH, Tercile.MID, Tercile.MID, Tercile.LOW, Tercile.LOW)
PASS: tuple[str, tuple[str, ...]] = ("PASS", ())

# PLAN BT13 proposed key values, repeated here as test literals (the product holds no default).
PROMO: dict[str, Any] = {
    "min_trades": 200,
    "min_n_eff": 150,
    "min_days": 365,
    "min_regimes": 3,
    "min_symbols": 5,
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
EXTERNAL_GOOD: dict[str, Decimal | None] = {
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
    "leakage_flags": D(0),
    "locked_test_passed": D(1),
}


# --------------------------------------------------------------------------- fixtures


def make_wide_job() -> JobSpec:
    """The shared synthetic job with a pre-registered window that holds 2024 and 2025."""
    job = make_job()
    window = TimeWindow(start_ns=0, end_ns=(START_DAY + 1000) * DAY_NS)
    experiment = job.experiment.model_copy(update={"window": window})
    return job.model_copy(update={"experiment": experiment})


def episode(mod: ModuleType, ref: str, *, day: int, net: Decimal, **changes: Any) -> Any:
    """One episode; gross = net + 0.1 STRESS cost, BASE net = net + 0.05 unless changed."""
    hour = changes.pop("hour", 1)
    symbol = changes.pop("symbol", "BTCUSDT")
    fields: dict[str, Any] = {
        "episode_ref": ref,
        "key": InstrumentKey(ContractVenue.USD_M, symbol),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "entry_ns": (START_DAY + day) * DAY_NS + hour * HOUR_NS,
        "regime": RegimeBucket.UP_NORMAL,
        "liquidity_tercile": Tercile.HIGH,
        "cluster_ref": "c0",
        "gross_r": net + COST,
        "stress_cost_r": COST,
        "stress_net_r": net,
        "base_net_r": net + BASE_SAVING,
        "hypothetical_only": False,
        "model_versions_sha256": MODELS,
        **changes,
    }
    return mod.EpisodeOutcome(**fields)


def planted(
    mod: ModuleType,
    *,
    rounds: range = range(30),
    boost: Decimal = ZERO,
    base_boost: Decimal = ZERO,
    hypothetical: str = "",
    models: str = MODELS,
) -> list[Any]:
    """The planted set; ``boost`` lifts STRESS (and gross) R of BTCUSDT, ``base_boost`` its BASE."""
    rows: list[Any] = []
    for j in rounds:
        start = j * 24 if j < 15 else 366 + (j - 15) * 24
        for p, symbol in enumerate(SYMBOLS):
            lift = boost if p == 0 else D(0)
            base_lift = base_boost if p == 0 else D(0)
            for hour, net in ((1, D("0.3")), (2, D("0.1"))):
                ref = f"ep-{j:02d}-{p}-{hour}"
                row = episode(
                    mod,
                    ref,
                    day=start + 4 * p,
                    net=net + lift,
                    hour=hour,
                    symbol=symbol,
                    regime=PLANTED_REGIMES[p % 3],
                    liquidity_tercile=PLANTED_TERCILES[p],
                    cluster_ref=f"round-{j:02d}",
                    base_net_r=net + lift + BASE_SAVING + base_lift,
                    hypothetical_only=ref == hypothetical,
                    model_versions_sha256=models,
                )
                rows.append(row)
    return rows


def build(
    mod: ModuleType,
    outcomes: list[Any],
    *,
    hac_lags: int | None = 1,
    trades: int | None = None,
    external: dict[str, Any] | None = None,
    window: TimeWindow = WINDOW,
) -> Any:
    return mod.build_report(
        make_wide_job(),
        sequence=1,
        trade_count=len(outcomes) if trades is None else trades,
        window=window,
        outcomes=outcomes,
        external=mod.ExternalMetrics(**{**EXTERNAL_GOOD, **(external or {})}),
        hac_lags=hac_lags,
    )


def evaluate(report: ReportRecord) -> lab_gate.LabGateResult:
    return lab_gate.evaluate(
        report,
        lab_gate.LabPromoValues(**PROMO),
        lab_gate.LabGateLimits(max_drawdown_fraction=USER_LIMIT),
    )


def judge(report: ReportRecord) -> tuple[str, tuple[str, ...]]:
    result = evaluate(report)
    return result.verdict.value, tuple(reason.value for reason in result.reasons)


def metric_values(report: ReportRecord) -> dict[str, Decimal | None]:
    return {metric.name: metric.value for metric in report.metrics}


def refusal(call: Callable[[], object]) -> str:
    """The refusal text of ``call``; an AssertionError when the input is accepted."""
    try:
        call()
    except (TypeError, ValueError) as caught:
        return str(caught)
    raise AssertionError("the input was accepted")


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


def _disable(guard: str) -> Callable[[str], str]:
    return _swap(guard, "if False:")


MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    # The five BT13 slice mutants.
    "concentration-over-net-total": _swap(
        "denominator = sum(positive, Fraction())",
        "denominator = sum((total for _, total in totals), Fraction())",
    ),
    "reads-base": _swap(
        "stress = tuple(row.stress_net_r for row in rows)",
        "stress = tuple(row.base_net_r for row in rows)",
    ),
    "hypothetical-pooled": _swap(
        "Decimal(sum(1 for row in rows if row.hypothetical_only))", "Decimal(0)"
    ),
    "thin-year-counted": _swap(
        "counted = year_n_eff is not None and year_n_eff >= MIN_CELL_N_EFF",
        "counted = year_n_eff is not None",
    ),
    "renamed-metric": _swap(
        "LabGateMetric.GROSS_OVER_COST.value", '"stress.gross_over_cost_ratio"'
    ),
    # Rounding, grouping, ordering and threshold mutants.
    "share-round-half-even": _swap(
        "_quantum(max(positive) / denominator, ROUND_CEILING)",
        "_quantum(max(positive) / denominator, ROUND_HALF_EVEN)",
    ),
    "year-strict": _swap("year_n_eff >= MIN_CELL_N_EFF", "year_n_eff > MIN_CELL_N_EFF"),
    "year-round-half-even": _swap(
        "_quantum(Fraction(positive, eligible), ROUND_FLOOR)",
        "_quantum(Fraction(positive, eligible), ROUND_HALF_EVEN)",
    ),
    "symbol-grouped-by-day": _swap(
        "concentration_share(values, symbols)", "concentration_share(values, days)"
    ),
    "regimes-all-cells": _swap(
        "Decimal(sum(1 for cell in cells if cell.counted))", "Decimal(len(cells))"
    ),
    "lags-dropped": _swap(
        "hac = hac_factor(values, lags=hac_lags)", "hac = hac_factor(values, lags=0)"
    ),
    "unsorted": _swap("return tuple(sorted(rows, key=_time_order))", "return rows"),
    "flag-at-30": _swap("effective >= FLAG_CELL_N_EFF", "effective >= MIN_CELL_N_EFF"),
    "cell-strict": _swap("self.effective_n >= MIN_CELL_N_EFF", "self.effective_n > MIN_CELL_N_EFF"),
    "context-version-ignored": _swap(" | {job.context.models.digest()}", ""),
    "empty-versions-counted": _swap(
        "Decimal(len(digests)) if rows else None", "Decimal(len(digests))"
    ),
    "cost-ratio-ceiling": _swap(
        "_quantum(_total(gross) / total_cost, ROUND_FLOOR)",
        "_quantum(_total(gross) / total_cost, ROUND_CEILING)",
    ),
    "trades-needed-floor": _swap(
        "Decimal(-(-needed.numerator // needed.denominator))",
        "Decimal(needed.numerator // needed.denominator)",
    ),
    "top-symbol-kept": _swap("if symbol != top", "if symbol"),
    "external-default": _swap(
        "getattr(external, field)", "(getattr(external, field) or Decimal(0))"
    ),
    "half-even-up": _swap(
        "twice > scaled.denominator or (twice == scaled.denominator and units % 2)",
        "twice >= scaled.denominator",
    ),
    # Input guards.
    "net-unchecked": _disable(
        "if Fraction(self.stress_net_r) != Fraction(self.gross_r) - Fraction(self.stress_cost_r):"
    ),
    "unknown-family-admitted": _disable("if self.family is not ContractFamily.CRYPTO_PERPETUAL:"),
    "count-unchecked": _disable("if len(outcomes) > MAX_EPISODES:"),
    "duplicates-admitted": _disable("if len({row.episode_ref for row in rows}) != len(rows):"),
    "window-unchecked": _disable(
        "if window.start_ns < span.start_ns or window.end_ns > span.end_ns:"
    ),
    "entry-unchecked": _disable(
        "if any(not window.start_ns <= row.entry_ns < window.end_ns for row in rows):"
    ),
    "trades-unchecked": _disable("if trade_count < len(rows):"),
    "untyped-input": _disable("if type(value) is not model:"),
}


@cache
def mutant(name: str) -> ModuleType:
    """The builder's source with one mutation, compiled in memory under a private module name."""
    module_name = "lab_report_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(compile(MUTANTS[name](SOURCE), lab_report.__file__, "exec"), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[..., None], names: tuple[str, ...], *args: Any) -> None:
    """Every named mutant turns the control RED; the unmutated copy keeps it GREEN."""
    control(mutant("identity"), *args)
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name), *args)


def test_every_registered_mutant_changes_the_source_at_one_anchor() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name


# --------------------------------------------------------------------------- end to end


GATE_NAMES = sorted(metric.value for metric in lab_gate.LabGateMetric)
COMPUTED_PLANTED: dict[str, Decimal | None] = {
    "evidence.hypothetical_only_rows": D(0),
    "evidence.model_version_sets": D(1),
    "sample.n_eff": D(360),  # 360 episodes, DEFF 1, HAC 1
    "sample.days": D(731),  # 2024-01-01 .. 2026-01-01
    "sample.regimes": D(3),  # three buckets of 120 episodes, n_eff 120 each
    "sample.symbols": D(6),
    "stress.concentration_symbol": D("0.166666666667"),  # 12 of 72, rounded up
    "stress.concentration_day": D("0.005555555556"),  # 0.4 of 72 (180 days), rounded up
    "stress.concentration_regime": D("0.333333333334"),  # 24 of 72, rounded up
    "stress.year_positive_fraction": D(1),  # 2024 and 2025, n_eff 180 each, both positive
    "stress.gross_over_cost": D(3),  # gross 108 over cost 36
    "stress.regime_negative_cells": D(0),
}
"""The gate metrics this module computes, with their hand-derived planted values."""


def control_planted_pass(mod: ModuleType) -> None:
    report = build(mod, planted(mod))
    assert judge(report) == PASS
    names = [metric.name for metric in report.metrics]
    assert [name for name in names if name in GATE_NAMES] == GATE_NAMES
    got = metric_values(report)
    assert {name: got[name] for name in COMPUTED_PLANTED} == COMPUTED_PLANTED
    assert ReportRecord.from_bytes(report.canonical_bytes()) == report
    report.require_job(make_wide_job())


def test_planted_clean_set_passes_the_gate_with_every_gate_name() -> None:
    control_planted_pass(lab_report)
    killed(control_planted_pass, ("renamed-metric", "share-round-half-even"))


def control_concentrated_symbol(mod: ModuleType) -> None:
    # BTCUSDT pairs lifted by 0.3 each: 30 x 1.0 of 30 + 5 x 12 = 90 is one third.
    report = build(mod, planted(mod, boost=D("0.3")))
    assert metric_values(report)["stress.concentration_symbol"] == D("0.333333333334")
    assert judge(report) == ("FAIL", ("LAB.CONCENTRATED_SYMBOL",))


def test_concentrated_symbol_fails_the_gate() -> None:
    control_concentrated_symbol(lab_report)
    killed(control_concentrated_symbol, ("symbol-grouped-by-day", "share-round-half-even"))


def control_thin(mod: ModuleType) -> None:
    # Rounds 0-4 only: 60 episodes, buckets of 20 (n_eff 20 < 30).
    report = build(mod, planted(mod, rounds=range(5)))
    assert metric_values(report)["sample.n_eff"] == D(60)
    expected = ("LAB.TRADES_BELOW_MIN", "LAB.N_EFF_BELOW_MIN", "LAB.REGIMES_BELOW_MIN")
    assert judge(report) == ("INSUFFICIENT_DATA", expected)


def test_thin_data_is_insufficient_data() -> None:
    control_thin(lab_report)
    killed(control_thin, ("regimes-all-cells",))


def control_unknown_lags(mod: ModuleType) -> None:
    report = build(mod, planted(mod), hac_lags=None)
    got = metric_values(report)
    assert (got["sample.n_eff"], got["stress.year_positive_fraction"]) == (None, None)
    assert got["sample.regimes"] == D(0)
    result = evaluate(report)
    assert result.verdict is lab_gate.LabGateVerdict.INSUFFICIENT_DATA
    assert [(finding.reason.value, finding.subject) for finding in result.findings] == [
        ("LAB.METRIC_MISSING", "sample.n_eff"),
        ("LAB.REGIMES_BELOW_MIN", "sample.regimes"),
        ("LAB.METRIC_MISSING", "stress.regime_negative_cells"),
        ("LAB.METRIC_MISSING", "stress.year_positive_fraction"),
    ]


def test_missing_hac_lags_leave_n_eff_null_and_the_report_insufficient() -> None:
    control_unknown_lags(lab_report)
    killed(control_unknown_lags, ("lags-dropped",))


def control_hypothetical(mod: ModuleType) -> None:
    report = build(mod, planted(mod, hypothetical="ep-07-2-1"))
    assert metric_values(report)["evidence.hypothetical_only_rows"] == D(1)
    assert judge(report) == ("FAIL", ("LAB.HYPOTHETICAL_POOLED",))


def test_hypothetical_row_is_counted_and_the_gate_refuses_it() -> None:
    control_hypothetical(lab_report)
    killed(control_hypothetical, ("hypothetical-pooled",))


def control_foreign_model_versions(mod: ModuleType) -> None:
    # Every row agrees on one set, but not the set the report context declares.
    report = build(mod, planted(mod, models=HASH_A))
    assert metric_values(report)["evidence.model_version_sets"] == D(2)
    assert judge(report) == ("FAIL", ("LAB.MODEL_VERSIONS_POOLED",))


def test_rows_of_another_model_version_set_are_pooled_evidence() -> None:
    control_foreign_model_versions(lab_report)
    killed(control_foreign_model_versions, ("context-version-ignored",))


def control_stress_not_base(mod: ModuleType) -> None:
    # BASE of BTCUSDT lifted: 30 x 1.1 = 33 of 108 = 11/36 -> 0.305555555556; STRESS stays 1/6.
    base_concentrated = build(mod, planted(mod, base_boost=D("0.3")))
    got = metric_values(base_concentrated)
    assert got["stress.concentration_symbol"] == D("0.166666666667")
    assert got["base.concentration_symbol"] == D("0.305555555556")
    assert judge(base_concentrated) == PASS
    stress_concentrated = build(mod, planted(mod, boost=D("0.3"), base_boost=D("-0.3")))
    assert metric_values(stress_concentrated)["base.concentration_symbol"] == D("0.166666666667")
    assert judge(stress_concentrated) == ("FAIL", ("LAB.CONCENTRATED_SYMBOL",))


def test_stress_metrics_read_stress_net_r_never_base() -> None:
    control_stress_not_base(lab_report)
    killed(control_stress_not_base, ("reads-base",))


def control_empty(mod: ModuleType) -> None:
    got = metric_values(build(mod, []))
    for name in (
        "evidence.model_version_sets",
        "sample.n_eff",
        "stress.concentration_symbol",
        "stress.year_positive_fraction",
        "stress.gross_over_cost",
        "display.gross_r_per_trade",
        "display.trades_needed",
    ):
        assert got[name] is None, name
    assert (got["evidence.hypothetical_only_rows"], got["sample.symbols"]) == (D(0), D(0))
    expected = (
        "LAB.METRIC_MISSING",
        "LAB.TRADES_BELOW_MIN",
        "LAB.REGIMES_BELOW_MIN",
        "LAB.SYMBOLS_BELOW_MIN",
    )
    assert judge(build(mod, [])) == ("INSUFFICIENT_DATA", expected)


def test_no_episode_leaves_evidence_null_never_zero() -> None:
    control_empty(lab_report)
    killed(control_empty, ("empty-versions-counted",))


def control_external_null(mod: ModuleType, field: str) -> None:
    name = mod.EXTERNAL_METRICS[field].value
    report = build(mod, planted(mod), external={field: None})
    assert metric_values(report)[name] is None
    result = evaluate(report)
    assert result.verdict is lab_gate.LabGateVerdict.INSUFFICIENT_DATA
    assert [(finding.reason.value, finding.subject) for finding in result.findings] == [
        ("LAB.METRIC_MISSING", name)
    ]


@pytest.mark.parametrize("field", sorted(EXTERNAL_GOOD))
def test_missing_external_value_stays_null_never_a_default(field: str) -> None:
    control_external_null(lab_report, field)
    killed(control_external_null, ("external-default",), field)


def test_external_table_names_each_field_once() -> None:
    assert tuple(lab_report.EXTERNAL_METRICS) == tuple(lab_report.ExternalMetrics.model_fields)
    assert set(EXTERNAL_GOOD) == set(lab_report.EXTERNAL_METRICS)
    external = {metric.value for metric in lab_report.EXTERNAL_METRICS.values()}
    assert external | set(COMPUTED_PLANTED) == set(GATE_NAMES)
    assert not external & set(COMPUTED_PLANTED)


# --------------------------------------------------------------------------- kernels


def control_concentration(mod: ModuleType) -> None:
    rows = [
        episode(mod, "e1", day=0, net=D(3), cluster_ref="a"),
        episode(mod, "e2", day=1, net=D(1), symbol="ETHUSDT", regime=RegimeBucket.RANGE_NORMAL),
        episode(
            mod,
            "e3",
            day=1,
            hour=2,
            net=D(-2),
            symbol="SOLUSDT",
            regime=RegimeBucket.DOWN_NORMAL,
            cluster_ref="a",
        ),
        episode(mod, "e4", day=2, net=D(1), symbol="ETHUSDT"),
    ]
    got = metric_values(build(mod, rows))
    # symbol: BTC 3, ETH 2, SOL -2 -> 3 of 5; day: 3, -1, 1 -> 3 of 4; regime: UP 4, RANGE 1,
    # DOWN -2 -> 4 of 5. Over the net total the shares would be 1, 1 and 4/3.
    assert got["stress.concentration_symbol"] == D("0.6")
    assert got["stress.concentration_day"] == D("0.75")
    assert got["stress.concentration_regime"] == D("0.8")
    # BASE (net + 0.05): BTC 3.05, ETH 2.1, SOL -1.95 -> 61/103 = 0.59223300970873..., rounded up.
    assert got["base.concentration_symbol"] == D("0.592233009709")
    assert mod.concentration_share((D(-1), D(-2)), ("A", "B")) is None
    assert mod.concentration_share((D(0),), ("A",)) is None
    assert mod.concentration_share((), ()) is None


def test_concentration_is_a_share_of_the_positive_contribution() -> None:
    control_concentration(lab_report)
    killed(control_concentration, ("concentration-over-net-total",))


def year_series() -> tuple[tuple[Decimal, ...], tuple[int, ...], tuple[str, ...]]:
    """2022: 28 positive (n_eff 28); 2023, 2024: 30 positive; 2025: 30 negative (n_eff 30)."""
    values: list[Decimal] = []
    years: list[int] = []
    clusters: list[str] = []
    for year, count, high, low in (
        (2022, 28, D("0.3"), D("0.1")),
        (2023, 30, D("0.3"), D("0.1")),
        (2024, 30, D("0.3"), D("0.1")),
        (2025, 30, D("-0.1"), D("-0.3")),
    ):
        for index in range(count):
            values.append(high if index % 2 == 0 else low)
            years.append(year)
            clusters.append(f"{year}-{index // 4}")
    return tuple(values), tuple(years), tuple(clusters)


def control_years(mod: ModuleType) -> None:
    values, years, clusters = year_series()
    # Eligible 2023, 2024, 2025; positive 2023, 2024: 2/3 rounded down.
    share = mod.year_positive_share(values, years, clusters, hac_lags=1)
    assert share == D("0.666666666666")
    assert mod.year_positive_share(values[:28], years[:28], clusters[:28], hac_lags=1) is None


def test_year_share_counts_only_years_with_n_eff_at_least_30() -> None:
    control_years(lab_report)
    killed(control_years, ("thin-year-counted", "year-strict", "year-round-half-even"))


def control_n_eff(mod: ModuleType) -> None:
    # Time order: net 1, 1, -1, -1 in clusters a, b, a, b: cluster residual sums 0 -> DEFF 1;
    # lag-1 autocovariance 0.25, gamma0 1 -> HAC 1 + 2 x 0.5 x 0.25 = 1.25; n_eff 4 / 1.25 = 3.2.
    # Taken in the given order (1, -1, 1, -1) the HAC factor would be 1 and n_eff 4.
    rows = [
        episode(mod, f"e{index}", day=index, net=net, cluster_ref=cluster)
        for index, (net, cluster) in enumerate(
            ((D(1), "a"), (D(1), "b"), (D(-1), "a"), (D(-1), "b"))
        )
    ]
    shuffled = [rows[0], rows[2], rows[1], rows[3]]
    assert metric_values(build(mod, shuffled, hac_lags=1))["sample.n_eff"] == D("3.2")
    assert metric_values(build(mod, shuffled, hac_lags=0))["sample.n_eff"] == D(4)
    assert metric_values(build(mod, shuffled, hac_lags=None))["sample.n_eff"] is None


def test_n_eff_uses_time_order_clusters_and_the_explicit_lags() -> None:
    control_n_eff(lab_report)
    killed(control_n_eff, ("unsorted", "lags-dropped"))


def cell_rows(mod: ModuleType) -> list[Any]:
    rows: list[Any] = []
    for bucket, count, high, low in (
        (RegimeBucket.DOWN_HIGH, 50, D("-0.3"), D("-0.1")),
        (RegimeBucket.DOWN_NORMAL, 48, D("-0.3"), D("-0.1")),
        (RegimeBucket.RANGE_HIGH, 30, D("0.3"), D("0.1")),
        (RegimeBucket.RANGE_NORMAL, 28, D("0.3"), D("0.1")),
    ):
        for index in range(count):
            row = episode(
                mod,
                f"{bucket.value}-{index}",
                day=len(rows),
                net=high if index % 2 == 0 else low,
                regime=bucket,
                cluster_ref=f"{bucket.value}-{index // 4}",
            )
            rows.append(row)
    for index, net in enumerate((D("0.3"), D("0.1"))):
        row = episode(
            mod,
            f"UP_HIGH-{index}",
            day=len(rows),
            net=net,
            regime=RegimeBucket.UP_HIGH,
            cluster_ref=f"UP_HIGH-{index}",
        )
        rows.append(row)
    return rows


CELL_FIELDS = ("episodes", "n_eff", "stress_net_r_mean", "ucb90", "negative_flag")


def control_cells(mod: ModuleType) -> None:
    got = metric_values(build(mod, cell_rows(mod)))

    def cell(bucket: RegimeBucket) -> list[Decimal | None]:
        return [got[f"display.regime.{bucket.value}.{name}"] for name in CELL_FIELDS]

    # DOWN_HIGH: mean -0.2, sample variance 0.5/49, n_eff 50 -> sd/sqrt(n_eff) = 1/70;
    # UCB90 = -0.2 + 1.2816/70 = -0.18169142857142... -> flagged (n_eff >= 50, UCB90 < 0).
    assert cell(RegimeBucket.DOWN_HIGH) == [D(50), D(50), D("-0.2"), D("-0.181691428571"), D(1)]
    down_normal = cell(RegimeBucket.DOWN_NORMAL)
    assert down_normal[:3] == [D(48), D(48), D("-0.2")]
    assert (ucb := down_normal[3]) is not None
    assert ucb < 0
    assert down_normal[4] == D(0)  # n_eff 48 < 50: not flagged
    assert got["display.regime.RANGE_HIGH.n_eff"] == D(30)
    assert got["display.regime.RANGE_NORMAL.n_eff"] == D(28)
    # UP_HIGH: 0.3, 0.1 in two clusters: n_eff 2, sd/sqrt(2) = 0.1, UCB90 0.2 + 0.12816.
    assert cell(RegimeBucket.UP_HIGH) == [D(2), D(2), D("0.2"), D("0.32816"), D(0)]
    assert cell(RegimeBucket.UP_NORMAL) == [D(0), None, None, None, None]
    assert got["sample.regimes"] == D(3)  # n_eff 50, 48 and 30
    assert got["display.regime_negative_cells"] == D(1)


def test_regime_cells_report_n_eff_ucb90_and_the_negative_flag() -> None:
    control_cells(lab_report)
    killed(control_cells, ("flag-at-30", "cell-strict"))


def control_cost_ratio(mod: ModuleType) -> None:
    assert mod.gross_over_cost_ratio((D(1),), (D(3),)) == D("0.333333333333")
    assert mod.gross_over_cost_ratio((D(2), D("0.5")), (D("0.5"), D("0.5"))) == D("2.5")
    assert mod.gross_over_cost_ratio((D(1),), (D(0),)) is None
    assert mod.gross_over_cost_ratio((D(1),), (D("-0.1"),)) is None


def test_gross_over_cost_is_rounded_down_and_null_without_a_positive_cost() -> None:
    control_cost_ratio(lab_report)
    killed(control_cost_ratio, ("cost-ratio-ceiling",))


def control_trades_needed(mod: ModuleType) -> None:
    # (-1, 3): mean 1, sample variance 8 -> 1.645^2 x 8 = 21.6482, rounded up.
    assert mod.trades_needed((D(-1), D(3))) == D(22)
    assert mod.trades_needed((D(2), D(2))) == D(0)
    assert mod.trades_needed((D(-3), D(1))) is None
    assert mod.trades_needed((D(1),)) is None


def test_trades_needed_is_the_fixed_formula_rounded_up() -> None:
    control_trades_needed(lab_report)
    killed(control_trades_needed, ("trades-needed-floor",))


GROUP_FIELDS = ("episodes", "stress_net_r_total", "stress_net_r_mean")


def control_side_by_side(mod: ModuleType) -> None:
    rows = [
        episode(mod, "e1", day=0, net=D(2)),
        episode(mod, "e2", day=1, net=D(1)),
        episode(mod, "e3", day=2, net=D(1), symbol="ETHUSDT", liquidity_tercile=Tercile.MID),
        episode(mod, "e4", day=3, net=D(-1), symbol="SOLUSDT", liquidity_tercile=Tercile.LOW),
    ]
    got = metric_values(build(mod, rows, trades=8))
    side_by_side = {
        "gross_r": (D("3.4"), D("0.425")),
        "stress_cost_r": (D("0.4"), D("0.05")),
        "stress_net_r": (D(3), D("0.375")),
        "base_net_r": (D("3.2"), D("0.4")),
    }
    for name, (total, per_trade) in side_by_side.items():
        assert (got[f"display.{name}_total"], got[f"display.{name}_per_trade"]) == (
            total,
            per_trade,
        )
    assert (got["display.episodes"], got["display.stress_net_r_mean"]) == (D(4), D("0.75"))
    # Mean 0.75, sample variance 4.75/3 -> 1.645^2 x 1.5833.../0.5625 = 7.6169..., up to 8.
    assert got["display.trades_needed"] == D(8)
    # Top symbol BTCUSDT (3); ETH 1 and SOL -1 remain.
    without = [got[f"display.without_top_symbol.{name}"] for name in GROUP_FIELDS]
    assert without == [D(2), D(0), D(0)]
    terciles = {
        tercile: [got[f"display.liquidity_tercile.{tercile}.{name}"] for name in GROUP_FIELDS]
        for tercile in ("HIGH", "MID", "LOW")
    }
    assert terciles == {
        "HIGH": [D(2), D(3), D("1.5")],
        "MID": [D(1), D(1), D(1)],
        "LOW": [D(1), D(-1), D(-1)],
    }


def test_gross_costs_net_side_by_side_without_top_symbol_and_by_tercile() -> None:
    control_side_by_side(lab_report)
    killed(control_side_by_side, ("top-symbol-kept",))


@pytest.mark.parametrize(
    "family", [family for family in ContractFamily if family is not ContractFamily.CRYPTO_PERPETUAL]
)
def test_retired_or_unknown_contract_families_are_refused(family: ContractFamily) -> None:
    episode(lab_report, "healthy", day=0, net=D(1))
    assert "supported crypto perpetual" in refusal(
        lambda: episode(lab_report, "retired", day=0, net=D(1), family=family)
    )


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_reports_accept_current_linear_perpetual_venue_segments(segment: ContractVenue) -> None:
    row = episode(lab_report, "healthy", day=0, net=D(1), key=InstrumentKey(segment, "BTCUSDT"))
    assert build(lab_report, [row]).trade_count == 1


def test_coin_m_segment_is_refused_even_with_a_crypto_family_label() -> None:
    assert "supported linear perpetual venue segment" in refusal(
        lambda: episode(
            lab_report,
            "inverse",
            day=0,
            net=D(1),
            key=InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
        )
    )


# --------------------------------------------------------------------------- refusals


def two_rows(mod: ModuleType, **second: Any) -> list[Any]:
    first = episode(mod, "e0", day=0, net=D(1))
    return [first, episode(mod, "e1", day=1, net=D(2), **second)]


def control_duplicate(mod: ModuleType) -> None:
    assert build(mod, two_rows(mod)).trade_count == 2
    assert "DUPLICATE_EPISODE" in refusal(lambda: build(mod, two_rows(mod, episode_ref="e0")))


def control_inconsistent_net(mod: ModuleType) -> None:
    episode(mod, "e0", day=0, net=D(1))
    bad = refusal(lambda: episode(mod, "e0", day=0, net=D(1), stress_net_r=D("0.95")))
    assert "gross R minus STRESS cost R" in bad


def control_unknown_family(mod: ModuleType) -> None:
    episode(mod, "e0", day=0, net=D(1))
    assert "supported crypto perpetual" in refusal(
        lambda: episode(mod, "e0", day=0, net=D(1), family=ContractFamily.UNKNOWN)
    )


def control_window(mod: ModuleType) -> None:
    end = make_wide_job().experiment.window.end_ns
    build(mod, two_rows(mod), window=TimeWindow(start_ns=WINDOW.start_ns, end_ns=end))
    beyond = TimeWindow(start_ns=WINDOW.start_ns, end_ns=end + 1)
    assert "WINDOW_OUTSIDE_EXPERIMENT" in refusal(lambda: build(mod, two_rows(mod), window=beyond))


def control_entry(mod: ModuleType) -> None:
    build(mod, [episode(mod, "e0", day=730, hour=23, net=D(1))])
    at_end = episode(mod, "e0", day=731, hour=0, net=D(1))  # the window is half open
    before = episode(mod, "e0", day=-1, hour=23, net=D(1))
    assert "ENTRY_OUTSIDE_WINDOW" in refusal(lambda: build(mod, [at_end]))
    assert "ENTRY_OUTSIDE_WINDOW" in refusal(lambda: build(mod, [before]))


def control_trades(mod: ModuleType) -> None:
    build(mod, two_rows(mod), trades=2)
    assert "TRADES_BELOW_EPISODES" in refusal(lambda: build(mod, two_rows(mod), trades=1))


def control_count(mod: ModuleType) -> None:
    row = episode(mod, "e0", day=0, net=D(1))
    build(mod, [row])
    too_many = [row] * (mod.MAX_EPISODES + 1)
    assert "TOO_MANY_EPISODES" in refusal(lambda: build(mod, too_many))


def control_lags(mod: ModuleType) -> None:
    build(mod, two_rows(mod), hac_lags=0)
    assert "exact integer" in refusal(lambda: build(mod, two_rows(mod), hac_lags=-1))
    assert "exact integer" in refusal(lambda: build(mod, two_rows(mod), hac_lags=True))


def control_untyped(mod: ModuleType) -> None:
    job = make_wide_job()
    external = mod.ExternalMetrics(**EXTERNAL_GOOD)

    def call(**changes: Any) -> Any:
        arguments: dict[str, Any] = {
            "sequence": 1,
            "trade_count": 0,
            "window": WINDOW,
            "outcomes": [],
            "external": external,
            "hac_lags": 1,
            **changes,
        }
        return mod.build_report(job, **arguments)

    call()
    assert "exact typed" in refusal(lambda: call(external=None))
    assert "exact typed" in refusal(lambda: call(window=None))
    assert "explicit tuple or list" in refusal(lambda: call(outcomes=iter(())))


REFUSALS: dict[str, tuple[Callable[[ModuleType], None], str]] = {
    "duplicate": (control_duplicate, "duplicates-admitted"),
    "inconsistent_net": (control_inconsistent_net, "net-unchecked"),
    "unknown_family": (control_unknown_family, "unknown-family-admitted"),
    "window": (control_window, "window-unchecked"),
    "entry": (control_entry, "entry-unchecked"),
    "trades": (control_trades, "trades-unchecked"),
    "count": (control_count, "count-unchecked"),
    "lags": (control_lags, "lags-dropped"),
    "untyped": (control_untyped, "untyped-input"),
}


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_malformed_input_is_refused_after_a_healthy_control(case: str) -> None:
    control, mutant_name = REFUSALS[case]
    control(lab_report)
    killed(control, (mutant_name,))


# --------------------------------------------------------------------------- purity


def test_report_module_stays_pure_l0() -> None:
    tree = ast.parse(SOURCE)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported.add(node.module)
    assert imported == {
        "collections.abc",
        "dataclasses",
        "datetime",
        "decimal",
        "enum",
        "fractions",
        "types",
        "typing",
        "pydantic",
        "trader_domain.brain_pack",
        "trader_domain.contract_family",
        "trader_domain.cost_table",
        "trader_domain.lab_gate",
        "trader_domain.lab_records",
        "trader_domain.lab_spec",
        "trader_domain.lab_stats",
        "trader_domain.lab_vocab",
        "trader_domain.learn_stats",
        "trader_domain.risk_records",
        "trader_domain.venues",
    }
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"open", "float", "print", "input", "hash", "id", "round", "eval", "exec"}


def control_quantum(mod: ModuleType) -> None:
    assert D(1) / mod._SCALE == OUTPUT_QUANTUM
    tie_even = Fraction(5, 2) / 10**12  # 2.5e-12: half-even keeps 2e-12
    tie_odd = Fraction(7, 2) / 10**12  # 3.5e-12: half-even goes to 4e-12
    assert mod._quantum(tie_even, ROUND_HALF_EVEN) == D("2E-12")
    assert mod._quantum(tie_odd, ROUND_HALF_EVEN) == D("4E-12")
    assert mod._quantum(-tie_even, ROUND_HALF_EVEN) == D("-2E-12")
    assert mod._quantum(Fraction(-1, 3), ROUND_FLOOR) == D("-0.333333333334")
    assert mod._quantum(Fraction(-1, 3), ROUND_CEILING) == D("-0.333333333333")


def test_quantum_is_exact_on_the_learning_output_quantum() -> None:
    control_quantum(lab_report)
    killed(control_quantum, ("half-even-up",))


def test_report_seals_chronological_raw_stress_returns_and_explicit_blocks() -> None:
    job = make_wide_job()
    rows = [
        episode(lab_report, "later", day=1, net=D("-0.2")),
        episode(lab_report, "earlier", day=0, net=D("0.4")),
    ]
    arguments: dict[str, Any] = {
        "sequence": 1,
        "trade_count": 2,
        "window": WINDOW,
        "outcomes": rows,
        "external": lab_report.ExternalMetrics(**EXTERNAL_GOOD),
        "hac_lags": 1,
    }
    without = metric_values(lab_report.build_report(job, **arguments))
    assert {
        name: value for name, value in without.items() if name.startswith("stress.return.")
    } == {"stress.return.000000": D("0.4"), "stress.return.000001": D("-0.2")}
    assert not any(name.startswith("stress.block.") for name in without)
    blocks = CandidateBlocks(candidate_ref=job.trial_ref, scores=(D("0.1"), D("-0.3")))
    with_blocks = metric_values(lab_report.build_report(job, blocks=blocks, **arguments))
    assert {
        name: value for name, value in with_blocks.items() if name.startswith("stress.block.")
    } == {"stress.block.000000": D("0.1"), "stress.block.000001": D("-0.3")}
    wrong = CandidateBlocks(candidate_ref="another-trial", scores=blocks.scores)
    assert "exact registered trial" in refusal(
        lambda: lab_report.build_report(job, blocks=wrong, **arguments)
    )


def test_negative_regime_cell_is_gate_evidence_even_when_display_rows_are_ignored() -> None:
    report = build(lab_report, cell_rows(lab_report))
    assert metric_values(report)["stress.regime_negative_cells"] == D(1)
    # Isolate the causal gate clause while retaining all other healthy planted metrics.
    healthy = build(lab_report, planted(lab_report))
    metrics = tuple(
        metric.model_copy(update={"value": D(1)})
        if metric.name == "stress.regime_negative_cells"
        else metric
        for metric in healthy.metrics
    )
    assert judge(healthy.model_copy(update={"metrics": metrics})) == (
        "FAIL",
        ("LAB.NEGATIVE_REGIME_CELL",),
    )


def test_only_exact_registered_zero_regimes_exempt_a_negative_bucket() -> None:
    job = make_wide_job()
    arguments: dict[str, Any] = {
        "sequence": 1,
        "trade_count": len(cell_rows(lab_report)),
        "window": WINDOW,
        "outcomes": cell_rows(lab_report),
        "external": lab_report.ExternalMetrics(**EXTERNAL_GOOD),
        "hac_lags": 1,
    }
    registered = lab_report.RegisteredZeroRegimes(
        parameters_sha256=job.parameters_sha256, buckets=(RegimeBucket.DOWN_HIGH,)
    )
    ordinary = metric_values(lab_report.build_report(job, **arguments))
    exempt = metric_values(lab_report.build_report(job, zero_regimes=registered, **arguments))
    assert ordinary["stress.regime_negative_cells"] == D(1)
    assert exempt["stress.regime_negative_cells"] == D(0)
    assert exempt["display.regime_negative_cells"] == D(1)
    wrong = registered.model_copy(update={"parameters_sha256": HASH_A})
    assert "exact registered parameters" in refusal(
        lambda: lab_report.build_report(job, zero_regimes=wrong, **arguments)
    )
    wrong_bucket = lab_report.RegisteredZeroRegimes(
        parameters_sha256=job.parameters_sha256, buckets=(RegimeBucket.DOWN_NORMAL,)
    )
    not_exempt = metric_values(lab_report.build_report(job, zero_regimes=wrong_bucket, **arguments))
    assert not_exempt["stress.regime_negative_cells"] == D(1)
