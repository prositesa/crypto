"""BT7 primary worked examples, independent Fraction oracles and strict native inputs."""

from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest
from pydantic import ValidationError

from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_stats import (
    CandidateBlocks,
    SearchSize,
    bootstrap_estimate,
    correlation_clusters,
    deflation_report,
    dsr,
    empirical_quantile,
    expected_max_sharpe,
    grouped_returns,
    matched_baseline_p,
    max_drawdown,
    pbo_cscv,
    politis_white_block,
    psr,
    raw_moments,
    stationary_indices,
    time_under_water,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stats import LEARN_CTX, design_effect, n_eff, normal_cdf

D = Decimal


def _rows() -> tuple[CandidateBlocks, ...]:
    # Independent integer/Fraction oracle saved in canonical BT7 cache; third row is CASH.
    return (
        CandidateBlocks(candidate_ref="A", scores=tuple(map(D, (-1, 0, 2, 2)))),
        CandidateBlocks(candidate_ref="B", scores=tuple(map(D, (3, 0, -1, -4)))),
    )


@pytest.mark.parametrize(
    ("z", "expected"),
    [
        ("0", "0.5"),
        ("1", "0.841344746069"),
        ("-1", "0.158655253931"),
        ("3", "0.998650101968"),
        ("-3", "0.001349898032"),
        ("1e1000000", "1"),
        ("-1e1000000", "0"),
    ],
)
def test_public_shared_cdf_matches_independent_fixed_normals(z: str, expected: str) -> None:
    assert normal_cdf(D(z)) == D(expected)


@pytest.mark.parametrize("bad", [0.5, True, "0.5", 1, D("NaN"), D("Infinity")])
def test_cdf_and_stats_reject_native_numeric_corruption(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        normal_cdf(bad)
    with pytest.raises((TypeError, ValueError)):
        psr(bad, D(0), D(101), D(0), D(3))
    with pytest.raises((TypeError, ValueError)):
        raw_moments((D(1), bad))
    with pytest.raises((TypeError, ValueError)):
        CandidateBlocks(candidate_ref="corrupt", scores=(D(1), bad))


def test_official_json_text_decodes_but_native_text_cannot_be_rescued() -> None:
    row = CandidateBlocks.from_bytes(b'{"candidate_ref":"json","scores":["0","1"]}')
    assert row.scores == (D(0), D(1))
    assert normal_cdf(row.scores[0]) == D("0.5")
    object.__setattr__(row, "scores", ("0", "1"))
    with pytest.raises(ValidationError):
        pbo_cscv((row,), minimum_candidates=1, cash_dominance_max=D("0.5"))
    with pytest.raises(ValidationError):
        row.canonical_bytes()


def test_psr_core_and_dependence_match_independent_fraction_oracles() -> None:
    estimate = psr(D("0.1"), D(0), D(101), D(0), D(3))
    exact = Fraction(200, 201)
    assert estimate is not None
    with localcontext(LEARN_CTX):
        assert abs(estimate.z_squared - D(exact.numerator) / D(exact.denominator)) < D("1e-32")
    deff = design_effect((D(1), D(0), D("-0.5"), D("-0.5")), ("a", "a", "b", "b"))
    assert deff == D(2)
    assert n_eff((D(1),) * 8, deff=deff, hac=D(1)) == D(4)


def test_primary_dsr_worked_example_uses_raw_skew_kurt_and_all_trials() -> None:
    # Bailey/Lopez de Prado2014: 250 days/year, annual SR2.5, 100 trials,
    # variance0.5/250, T1250, skew-3, RAW kurtosis10. Published 4dp goldens.
    with localcontext(LEARN_CTX):
        sr = D("2.5") / D(250).sqrt()
        threshold = expected_max_sharpe(100, D("0.002"), D(1250))
        estimate = dsr(
            sr, trials=100, variance=D("0.002"), effective_t=D(1250), skewness=D(-3), kurtosis=D(10)
        )
    assert threshold is not None
    assert estimate is not None
    assert threshold.quantize(D("0.0001")) == D("0.1132")
    assert estimate.probability.quantize(D("0.0001")) == D("0.9004")
    report = deflation_report(
        sr,
        family=SearchSize(trials=10, variance=D("0.002")),
        global_search=SearchSize(trials=100, variance=D("0.002")),
        effective_t=D(1250),
        skewness=D(-3),
        kurtosis=D(10),
    )
    assert report.family is not None
    assert report.global_search is not None
    assert report.family.probability > report.global_search.probability
    assert (report.family_trials, report.global_trials) == (10, 100)


def test_unknown_and_degenerate_variance_never_become_confident_zero_noise() -> None:
    assert raw_moments(()) is None
    constant = raw_moments((D(1),) * 4)
    assert constant is not None
    assert constant.sharpe is None
    assert constant.kurtosis is None
    assert psr(D(1), D(0), D(1), D(0), D(3)) is None
    assert psr(D(1), D(0), D(10), D(10), D(1)) is None
    assert expected_max_sharpe(2, D(0), D(1)) is None
    assert expected_max_sharpe(1, D(0), D(10)) == 0
    assert expected_max_sharpe(10, D(0), D(100)) == expected_max_sharpe(10, D("0.01"), D(100))
    skewed = raw_moments((D(-1), D(1), D(100)))
    assert skewed is not None
    assert skewed.skewness is not None
    assert skewed.skewness > 0


def test_cscv_cash_three_by_four_golden_includes_every_combination_and_rank() -> None:
    estimate = pbo_cscv(_rows(), minimum_candidates=2, cash_dominance_max=D("0.5"))
    assert estimate.probability == D("0.666666666667")
    assert estimate.status == "ESTIMATE"
    assert estimate.cash_selection_share == 0
    assert [(x.in_sample, x.selected, x.out_of_sample_rank) for x in estimate.folds] == [
        ((0, 1), "B", D(1)),
        ((0, 2), "B", D(1)),
        ((0, 3), "A", D(3)),
        ((1, 2), "A", D(3)),
        ((1, 3), "A", D(2)),
        ((2, 3), "A", D(1)),
    ]
    assert [x.relative_rank for x in estimate.folds] == list(
        map(D, ("0.25", "0.25", "0.75", "0.75", "0.5", "0.25"))
    )
    assert sum(x.logit <= 0 for x in estimate.folds) == 4
    assert estimate == pbo_cscv(
        tuple(reversed(_rows())), minimum_candidates=2, cash_dominance_max=D("0.5")
    )


def test_cscv_has_924_folds_cash_tie_preference_and_visible_small_candidate_status() -> None:
    rows = (CandidateBlocks(candidate_ref="flat", scores=(D(0),) * 12),)
    estimate = pbo_cscv(rows, minimum_candidates=16, cash_dominance_max=D("0.5"))
    assert len(estimate.folds) == 924
    assert estimate.status == "NO_EDGE"
    assert estimate.cash_selection_share == 1
    assert all(x.selected == "CASH" and x.out_of_sample_rank == D("1.5") for x in estimate.folds)
    small = pbo_cscv(_rows(), minimum_candidates=16, cash_dominance_max=D("0.5"))
    assert small.status == "INSUFFICIENT_CANDIDATES"


def test_cscv_refuses_missing_synchronous_or_duplicate_or_oversized_matrix() -> None:
    with pytest.raises(ValidationError, match="CASH"):
        CandidateBlocks(candidate_ref="CASH", scores=(D(0), D(0)))
    with pytest.raises(ValueError, match="synchronous"):
        pbo_cscv(
            (_rows()[0], CandidateBlocks(candidate_ref="short", scores=(D(1), D(2)))),
            minimum_candidates=2,
            cash_dominance_max=D("0.5"),
        )
    with pytest.raises(ValueError, match="unique"):
        pbo_cscv((_rows()[0], _rows()[0]), minimum_candidates=2, cash_dominance_max=D("0.5"))
    for blocks in (3, 20):
        with pytest.raises(ValueError, match=r"even|bounded"):
            pbo_cscv(
                (CandidateBlocks(candidate_ref="x", scores=(D(1),) * blocks),),
                minimum_candidates=1,
                cash_dominance_max=D("0.5"),
            )


def test_complete_linkage_threshold_is_exact_and_not_a_transitive_single_link() -> None:
    # Orthogonal centered x/y: corr(x,4x+3y)=4/5 EXACT; corr(b,3x+4y)=24/25.
    x, y = (1, -1, 1, -1), (1, 1, -1, -1)
    rows = tuple(
        CandidateBlocks(
            candidate_ref=name, scores=tuple(D(a * u + b * v) for u, v in zip(x, y, strict=True))
        )
        for name, a, b in (("a", 1, 0), ("b", 4, 3), ("c", 3, 4))
    )
    assert correlation_clusters(rows, rho=D("0.8")) == (("a", "b"), ("c",))
    assert correlation_clusters(rows, rho=D("0.8000000000000000000000000000000001")) == (
        ("a",),
        ("b", "c"),
    )
    inverse = CandidateBlocks(candidate_ref="z", scores=tuple(-D(v) for v in x))
    assert correlation_clusters((rows[0], inverse), rho=D(1)) == (("a", "z"),)
    constants = (CandidateBlocks(candidate_ref="constant", scores=(D(1),) * 4), rows[0])
    assert len(correlation_clusters(constants, rho=D("0.8"))) == 2


def test_stationary_indices_match_independent_raw_word_reference_and_keep_blocks() -> None:
    stream = SplitMix64Stream(9)
    assert stationary_indices(12, block_length=4, stream=stream) == (
        4,
        5,
        6,
        5,
        6,
        1,
        2,
        3,
        9,
        10,
        5,
        6,
    )
    assert stream.counter == 16
    assert stationary_indices(12, block_length=4, stream=stream) != (
        4,
        5,
        6,
        5,
        6,
        1,
        2,
        3,
        9,
        10,
        5,
        6,
    )


def test_corrected_pw_matches_independent_fraction_covariance_and_high_precision_root() -> None:
    estimate = politis_white_block(tuple(map(D, range(64))), minimum=5, maximum=100)
    assert estimate is not None
    assert (estimate.selected, estimate.bandwidth, estimate.natural_cap) == (11, 13, 22)
    assert abs(estimate.unbounded - D("10.8285965896028646539238737814041283158006646194")) < D(
        "1e-30"
    )
    assert politis_white_block((D(1),) * 20, minimum=5, maximum=100) is None
    assert politis_white_block((D(1), D(2)), minimum=5, maximum=100) is None


def test_baseline_plus_one_quantile_and_max_drawdown_exact_boundaries() -> None:
    assert matched_baseline_p(D(10), (D(0), D(1), D(2), D(3))) == D("0.2")
    assert matched_baseline_p(D(2), (D(0), D(1), D(2), D(3))) == D("0.6")
    assert matched_baseline_p(D(1), ()) is None
    assert empirical_quantile((D(4), D(1), D(3), D(2)), D("0.25")) == 1
    assert empirical_quantile((D(4), D(1), D(3), D(2)), D(1)) == 4
    assert max_drawdown(tuple(map(D, (2, -1, -3, 2, 5, -2)))) == 4
    assert max_drawdown(()) is None


def test_bootstrap_reports_actual_draws_and_is_stream_reproducible() -> None:
    rows = tuple(map(D, (-1, 2, -2, 3, -1, 2)))
    one = bootstrap_estimate(
        rows, draws=50, block_length=5, alpha=D("0.1"), stream=SplitMix64Stream(12)
    )
    two = bootstrap_estimate(
        rows, draws=50, block_length=5, alpha=D("0.1"), stream=SplitMix64Stream(12)
    )
    assert one == two
    assert one is not None
    assert one.draws == 50
    assert one.drawdown_p95 >= 0
    assert 0 <= one.nonpositive_mean_probability <= 1
    assert (
        bootstrap_estimate((), draws=1, block_length=5, alpha=D("0.1"), stream=SplitMix64Stream(1))
        is None
    )
    with pytest.raises(ValueError, match="allocation"):
        bootstrap_estimate(
            (D(1),) * 10_000,
            draws=100_000,
            block_length=5,
            alpha=D("0.1"),
            stream=SplitMix64Stream(1),
        )


def test_shared_cdf_and_statistics_do_not_depend_on_callers_decimal_context() -> None:
    expected = pbo_cscv(_rows(), minimum_candidates=2, cash_dominance_max=D("0.5"))
    with localcontext() as ctx:
        ctx.prec = 6
        assert normal_cdf(D(1)) == D("0.841344746069")
        assert pbo_cscv(_rows(), minimum_candidates=2, cash_dominance_max=D("0.5")) == expected


def test_sequential_thresholds_reuse_existing_elond_instead_of_a_second_process() -> None:
    state = ELondBudget(alpha=D("0.05"))
    actual = []
    for _ in range(4):
        actual.append(state.next_threshold)
        state, passed = state.advance(log_e_value=D(0))
        assert passed is False
    assert actual == list(map(D, (40, 120, 240, 400)))


def test_observed_step_underwater_duration_matches_independent_interval_union() -> None:
    points = tuple(
        (time, D(value)) for time, value in ((0, 0), (10, 2), (20, 1), (30, 0), (40, 2), (50, 1))
    )
    result = time_under_water(points, as_of_ns=60)
    assert result is not None
    assert (result.total_ns, result.longest_ns, result.ongoing_ns, result.underwater_now) == (
        30,
        20,
        10,
        True,
    )
    assert result.method == "OBSERVED_STEP_EQUITY"
    assert result.observations == 6
    assert result.as_of_ns == 60
    recovery = time_under_water((*points, (60, D(2))), as_of_ns=70)
    assert recovery is not None
    assert recovery.total_ns == 30
    assert recovery.ongoing_ns == 0
    assert recovery.underwater_now is False
    assert recovery.longest_ns == 20


def test_time_underwater_does_not_invent_a_peak_before_the_first_observation() -> None:
    result = time_under_water(((10, D(-1)), (20, D(-2))), as_of_ns=30)
    assert result is not None
    assert result.total_ns == 10
    assert result.longest_ns == 10
    assert time_under_water((), as_of_ns=30) is None
    fresh = time_under_water(((10, D(0)), (20, D(-1))), as_of_ns=20)
    assert fresh is not None
    assert fresh.underwater_now is True
    assert fresh.ongoing_ns == 0


def test_exact_regime_group_additivity_preserves_negative_groups_and_labels() -> None:
    values = tuple(map(D, ("0.1", "-0.2", "0.3", "0.4")))
    result = grouped_returns(values, ("up", "down", "up", "down"))
    assert result == (("down", Fraction(1, 5)), ("up", Fraction(2, 5)))
    assert (
        sum((value for _, value in result), Fraction())
        == sum(map(Fraction, values), Fraction())
        == Fraction(3, 5)
    )
    assert grouped_returns((D(-1), D(2)), ("UP", "up")) == (
        ("UP", Fraction(-1)),
        ("up", Fraction(2)),
    )
    assert grouped_returns((), ()) == ()


@pytest.mark.parametrize("bad", [0.5, True, "0.5", D("NaN"), D("1e-1000000")])
def test_new_duration_and_additivity_methods_reject_corruption_before_fraction_work(
    bad: Any,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        time_under_water(((0, D(0)), (10, bad)), as_of_ns=20)
    with pytest.raises((TypeError, ValueError)):
        grouped_returns((bad,), ("regime",))


def test_duration_chronology_and_group_identity_missingness_are_not_repaired() -> None:
    for points, end in (
        (((0, D(0)), (0, D(1))), 10),
        (((10, D(0)), (5, D(1))), 20),
        (((0, D(0)), (10, D(1))), 9),
    ):
        with pytest.raises(ValueError, match="times"):
            time_under_water(points, as_of_ns=end)
    bad_time: Any = True
    with pytest.raises(ValueError, match="integer"):
        time_under_water(((bad_time, D(0)),), as_of_ns=20)
    with pytest.raises(ValueError, match="bounded"):
        time_under_water(((0, D(0)),) * 10_001, as_of_ns=20)
    with pytest.raises(ValueError, match="exactly one"):
        grouped_returns((D(1), D(2)), ("missing-one",))
    bad_group: Any = None
    with pytest.raises(ValueError, match="labels"):
        grouped_returns((D(1),), (bad_group,))


def test_duration_and_group_sums_are_invariant_to_ambient_decimal_precision() -> None:
    levels = ((0, D("1000000000000000000.0000000001")), (10, D("1000000000000000000.0000000000")))
    returns = (D("1000000000000000000.0000000001"), D("-1000000000000000000.0000000000"))
    expected = time_under_water(levels, as_of_ns=20)
    with localcontext() as ctx:
        ctx.prec = 6
        result = time_under_water(levels, as_of_ns=20)
        total = grouped_returns(returns, ("same", "same"))
    assert result == expected
    assert result is not None
    assert result.total_ns == 10
    assert total == (("same", Fraction(1, 10_000_000_000)),)
