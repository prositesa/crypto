"""Exact constants remain degenerate at the original statistical boundary."""

from decimal import Decimal

import pytest

from trader_domain.lab_report_numeric import statistical_values
from trader_domain.lab_stats import politis_white_block, raw_moments
from trader_domain.learn_records import ExactRatio

D = Decimal


@pytest.mark.parametrize(
    ("numerator", "denominator", "projected"),
    [
        (1, 3, "0.3333333333333333333333333333333333"),
        (-1, 3, "-0.3333333333333333333333333333333333"),
        (10, 3, "3.333333333333333333333333333333333"),
        (1, 3000000, "0.0000003333333333333333333333333333333333"),
    ],
)
def test_repeated_original_ratio_projection_has_no_invented_covariance(
    numerator: int, denominator: int, projected: str
) -> None:
    observations = (ExactRatio(numerator=numerator, denominator=denominator),) * 8
    rows = statistical_values(observations, max_values=8)
    assert rows == (D(projected),) * 8
    moments = raw_moments(observations)
    assert moments is not None
    assert moments.count == 8
    assert moments.mean == D(projected)
    assert moments.sample_variance == D(0)
    assert (moments.sharpe, moments.skewness, moments.kurtosis) == (None, None, None)
    assert politis_white_block(rows, minimum=1, maximum=100) is None


@pytest.mark.parametrize(
    ("value", "displayed_mean"),
    [
        ("1.234567890123456789012345678901234567890", "1.234567890123456789012345678901235"),
        ("-1.234567890123456789012345678901234567890", "-1.234567890123456789012345678901235"),
        ("1234567890123456789012345678901234567890", "1.234567890123456789012345678901235E+39"),
        (
            "0.000000000000000000001234567890123456789012345678901234567890",
            "1.234567890123456789012345678901235E-21",
        ),
        ("-125.000", "-125"),
        ("0", "0"),
    ],
)
def test_native_high_precision_constants_keep_original_mean_display_and_zero_variance(
    value: str, displayed_mean: str
) -> None:
    rows = (D(value),) * 8
    moments = raw_moments(rows)
    assert moments is not None
    assert moments.mean == D(displayed_mean)
    assert moments.sample_variance == D(0)
    assert (moments.sharpe, moments.skewness, moments.kurtosis) == (None, None, None)
    assert politis_white_block(rows, minimum=5, maximum=100) is None


def test_decimal_representations_compare_as_exact_values() -> None:
    rows = (D("-125"), D("-125.0"), D("-125.000"), D("-1.25E+2")) * 2
    moments = raw_moments(rows)
    assert moments is not None
    assert (moments.mean, moments.sample_variance) == (D(-125), D(0))
    assert moments.sharpe is None
    assert politis_white_block(rows, minimum=5, maximum=100) is None


def test_nonconstant_original_moment_and_pw_goldens_stay_nonconstant() -> None:
    moments = raw_moments((D(-1), D(1)))
    assert moments is not None
    assert (moments.mean, moments.sample_variance, moments.sharpe) == (D(0), D(2), D(0))
    assert (moments.skewness, moments.kurtosis) == (D(0), D(1))
    estimate = politis_white_block(tuple(map(D, range(64))), minimum=5, maximum=100)
    assert estimate is not None
    assert (estimate.selected, estimate.bandwidth, estimate.natural_cap) == (11, 13, 22)
    close_values = raw_moments((D("1e-30"), D("2e-30")) * 4)
    assert close_values is not None
    assert close_values.sample_variance > 0


@pytest.mark.parametrize(("minimum", "maximum"), [(0, 100), (5, 4)])
def test_constant_series_still_requires_valid_pw_allocation(minimum: int, maximum: int) -> None:
    with pytest.raises(ValueError, match="counts are native integers"):
        politis_white_block((D(1),) * 8, minimum=minimum, maximum=maximum)


def test_constant_short_series_still_has_no_estimate() -> None:
    assert raw_moments((D(1),)) is None
    assert politis_white_block((D(1),) * 5, minimum=5, maximum=100) is None


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity")])
def test_constant_invalid_native_values_are_still_refused(bad: Decimal) -> None:
    with pytest.raises(ValueError, match="learning arithmetic requires finite Decimal"):
        raw_moments((bad,) * 8)
    with pytest.raises(ValueError, match="learning arithmetic requires finite Decimal"):
        politis_white_block((bad,) * 8, minimum=5, maximum=100)
