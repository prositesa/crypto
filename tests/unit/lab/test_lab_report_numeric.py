"""Original report math consumes exact financial ratios without early display rounding.

Synthetic numeric observations reuse the original report/gate fixtures. They
claim no financial source custody, point-in-time labels or empirical acceptance.
"""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from tests.unit.lab.test_lab_report import (
    EXTERNAL_GOOD,
    HOUR_NS,
    START_DAY,
    WINDOW,
    build,
    make_wide_job,
    metric_values,
    planted,
)
from trader_domain import lab_report
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_table import Tercile
from trader_domain.lab_report import EpisodeOutcome, ExternalMetrics, build_report
from trader_domain.lab_report_numeric import ReportNumber, as_fraction, statistical_values
from trader_domain.lab_stats import grouped_returns, raw_moments
from trader_domain.learn_records import ExactRatio
from trader_domain.venues import InstrumentKey

D = Decimal


def ratio(numerator: int, denominator: int) -> ExactRatio:
    return ExactRatio(numerator=numerator, denominator=denominator)


def outcome(
    *, gross: ReportNumber, cost: ReportNumber, net: ReportNumber, base: ReportNumber
) -> EpisodeOutcome:
    job = make_wide_job()
    return EpisodeOutcome(
        episode_ref="synthetic-original-exact-episode",
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        entry_ns=START_DAY * 86_400_000_000_000 + HOUR_NS,
        regime=RegimeBucket.UP_NORMAL,
        liquidity_tercile=Tercile.HIGH,
        cluster_ref="synthetic-original-cluster",
        gross_r=gross,
        stress_cost_r=cost,
        stress_net_r=net,
        base_net_r=base,
        hypothetical_only=False,
        model_versions_sha256=job.context.models.digest(),
    )


def test_recurring_financial_identity_stays_exact_through_external_episode_roundtrip() -> None:
    row = outcome(gross=ratio(1, 3), cost=ratio(1, 6), net=ratio(1, 6), base=ratio(1, 6))
    assert as_fraction(row.gross_r) - as_fraction(row.stress_cost_r) == Fraction(1, 6)
    assert EpisodeOutcome.model_validate_json(row.canonical_bytes()) == row
    payload = loads_strict(row.canonical_bytes())
    assert isinstance(payload, dict)
    assert payload["gross_r"] == {"numerator": 1, "denominator": 3}
    displayed = statistical_values((ratio(1, 3), ratio(1, 6)), max_values=2)
    with pytest.raises(ValueError, match="gross R minus STRESS cost R"):
        outcome(gross=displayed[0], cost=displayed[1], net=displayed[1], base=displayed[1])


def test_external_unnormalized_ratio_is_still_refused_at_the_original_decoder() -> None:
    row = outcome(gross=ratio(1, 3), cost=ratio(1, 6), net=ratio(1, 6), base=ratio(1, 6))
    payload = loads_strict(row.canonical_bytes())
    assert isinstance(payload, dict)
    payload["gross_r"] = {"numerator": 2, "denominator": 6}
    with pytest.raises(ValueError, match="normalized"):
        EpisodeOutcome.model_validate_json(canonical_bytes(payload))


def test_native_decimals_keep_their_original_precision_and_legacy_wire() -> None:
    precise = D("1.00000000000000000000000000000000001")
    with localcontext() as context:
        context.prec = 6
        assert statistical_values((precise,), max_values=1) == (precise,)
        assert statistical_values((ratio(1, 3),), max_values=1) == (
            D("0.3333333333333333333333333333333333"),
        )
    row = outcome(gross=precise, cost=D(0), net=precise, base=precise)
    payload = loads_strict(row.canonical_bytes())
    assert isinstance(payload, dict)
    assert payload["gross_r"] == "1.00000000000000000000000000000000001"
    assert set(payload) == {
        "episode_ref",
        "key",
        "family",
        "entry_ns",
        "regime",
        "liquidity_tercile",
        "cluster_ref",
        "gross_r",
        "stress_cost_r",
        "stress_net_r",
        "base_net_r",
        "hypothetical_only",
        "model_versions_sha256",
    }
    report = build_report(
        make_wide_job(),
        sequence=1,
        trade_count=1,
        window=WINDOW,
        outcomes=(row,),
        external=ExternalMetrics(**EXTERNAL_GOOD),
        hac_lags=0,
    )
    assert metric_values(report)["stress.return.000000"] == precise


def test_all_terminating_ratio_report_outputs_match_original_decimal_bytes() -> None:
    legacy = planted(lab_report)
    exact = [
        EpisodeOutcome(
            **(
                dict(row)
                | {
                    name: ExactRatio.of(Fraction(getattr(row, name)))
                    for name in ("gross_r", "stress_cost_r", "stress_net_r", "base_net_r")
                }
            )
        )
        for row in legacy
    ]
    assert build(lab_report, exact).canonical_bytes() == build(lab_report, legacy).canonical_bytes()


def test_group_totals_and_concentration_retain_a_real_sub_precision_boundary() -> None:
    scale = 10**50
    values = (
        ratio(scale // 5 + 1, scale),
        ratio(scale // 5 - 1, scale),
        ratio(1, 5),
        ratio(1, 5),
        ratio(1, 5),
    )
    groups = ("a", "b", "c", "d", "e")
    assert lab_report.concentration_share(values, groups) == D("0.200000000001")
    assert lab_report.concentration_share(statistical_values(values, max_values=5), groups) == D(
        "0.200000000000"
    )
    assert grouped_returns((ratio(1, 3), ratio(-1, 3), ratio(1, 7)), ("a", "a", "b")) == (
        ("a", Fraction(0)),
        ("b", Fraction(1, 7)),
    )


def test_gross_cost_threshold_uses_original_ratios_before_directed_rounding() -> None:
    scale = 10**50
    gross = ExactRatio.of(Fraction(3, 2) - Fraction(1, scale))
    net = ExactRatio.of(Fraction(1, 2) - Fraction(1, scale))
    row = outcome(gross=gross, cost=ratio(1, 1), net=net, base=net)
    report = build_report(
        make_wide_job(),
        sequence=1,
        trade_count=1,
        window=WINDOW,
        outcomes=(row,),
        external=ExternalMetrics(**EXTERNAL_GOOD),
        hac_lags=0,
    )
    assert metric_values(report)["stress.gross_over_cost"] == D("1.499999999999")
    rounded = statistical_values((gross,), max_values=1)
    assert lab_report.gross_over_cost_ratio(rounded, (D(1),)) == D("1.500000000000")


def test_original_moment_kernel_and_input_allocation_are_reused() -> None:
    exact = (ratio(1, 2), ratio(3, 2), ratio(5, 2))
    expected = raw_moments((D("0.5"), D("1.5"), D("2.5")))
    assert raw_moments(exact) == expected
    assert expected is not None
    assert expected.mean == D("1.5")
    assert expected.sample_variance == D(1)
    with pytest.raises(ValueError, match="bounded explicit sequence"):
        statistical_values(exact, max_values=2)
    with pytest.raises(ValueError, match="admitted nonnegative count"):
        statistical_values(exact, max_values=True)
