"""Statistics of the risk engine (Phase 4 plan, task R5): kernels, gates, volatility, correlation,
scenarios and CVaR, the stress move and the stress loss.

Case ids follow the test plan: VT-01 goldens and the kernel hash, VT-05 the series gates, VT-07
the forming bar, CV-01..CV-07 the CVaR, CR-01..CR-05 the correlation. Captured numbers come from
the trimmed klines of ``tests/unit/risk/data`` (README there; ``stats_support``); the replays of
the captured sigmas and the ATR goldens live in ``tests/integration/risk``. Expected values are
written out or computed with ``fractions.Fraction`` / plain-float oracles, never with the engine.
"""

import dataclasses
import hashlib
import math
from collections.abc import Sequence
from decimal import ROUND_UP, Decimal, localcontext
from fractions import Fraction
from itertools import pairwise, permutations
from typing import Final

import pytest

from tests.unit.risk.stats_support import (
    CLOCK,
    LAST_1D_OPEN,
    LAST_1H_OPEN,
    LOWERED_BARS,
    NOW_MS,
    SYMBOLS,
    ceil_quantum,
    completeness_of,
    fixture_bars,
    make_bar,
    oracle_cvar,
    oracle_vol,
    series_of,
    stats_method,
    synthetic_bars,
)
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_stats import (
    CRASH_DAYS,
    RATIO_QUANTUM,
    BarClock,
    CoinSeries,
    CorrelationMatrix,
    CvarCandidate,
    CvarModel,
    ScenarioSet,
    StatsError,
    StressPosition,
    VolQuality,
    aligned_returns,
    beta,
    clusters,
    correlation_group,
    correlation_matrix,
    covariance,
    crash_move,
    cvar_used,
    fhs_scenarios,
    max_add_under_cvar,
    mean,
    pair_correlation,
    portfolio_cvar,
    position_stress_loss,
    quantize_ratio,
    rho_used,
    seasonal_profile,
    series_quality,
    sigma_floor,
    simple_returns,
    stress_floor,
    stress_loss,
    stress_move,
    variance,
    vol_estimate,
    worst_adverse_move,
)
from trader_domain.venues import InstrumentKey

LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
METHOD: Final = stats_method()
H1: Final = Timeframe.H1
D1: Final = Timeframe.D1
NORMAL_CVAR: Final = Fraction("1.4") * Fraction("2.3378")
"""The plan's normal CVaR factor at alpha 0.975 times the tail multiplier."""


def _code(error: pytest.ExceptionInfo[StatsError]) -> RiskCode:
    return error.value.code


def _f(values: Sequence[float]) -> list[Fraction]:
    return [Fraction(value) for value in values]


# ---------------------------------------------------------------------------------------------
# VT-01: kernels, quantize_ratio and the kernel hash
# ---------------------------------------------------------------------------------------------


def test_vt01_simple_returns_are_the_ratios_minus_one() -> None:
    closes = [100.0, 110.0, 99.0, 99.0]
    expected = [Fraction(110, 100) - 1, Fraction(99, 110) - 1, Fraction(0)]
    got = simple_returns(closes)
    assert len(got) == 3
    assert all(
        abs(Fraction(a) - b) < Fraction(1, 10**15) for a, b in zip(got, expected, strict=True)
    )
    assert simple_returns([5.0]) == ()


def test_vt01_mean_variance_and_covariance_are_the_population_moments() -> None:
    xs, ys = [1.0, 2.0, 4.0, 7.0], [2.0, 1.0, 0.0, -3.0]
    fx, fy = _f(xs), _f(ys)
    mx, my = sum(fx) / 4, sum(fy) / 4
    assert Fraction(mean(xs)) == mx
    assert Fraction(variance(xs)) == sum((x - mx) ** 2 for x in fx) / 4
    assert (
        Fraction(covariance(xs, ys))
        == sum((x - mx) * (y - my) for x, y in zip(fx, fy, strict=True)) / 4
    )


@pytest.mark.parametrize(
    ("call", "code"),
    [
        (lambda: mean([]), RiskCode.STATS_UNAVAILABLE),
        (lambda: variance([]), RiskCode.STATS_UNAVAILABLE),
        (lambda: mean([1.0, math.nan]), RiskCode.CALC_FAILURE),
        (lambda: variance([math.inf, 1.0]), RiskCode.CALC_FAILURE),
        (lambda: covariance([1.0, 2.0], [1.0, math.nan]), RiskCode.CALC_FAILURE),
        (lambda: covariance([1.0, 2.0], [1.0]), RiskCode.CALC_FAILURE),
        (lambda: simple_returns([100.0, math.nan, 101.0]), RiskCode.CALC_FAILURE),
        (lambda: simple_returns([100.0, 0.0]), RiskCode.CALC_FAILURE),
        (lambda: simple_returns([100.0, -1.0]), RiskCode.CALC_FAILURE),
        (lambda: pair_correlation([1.0, math.nan], [1.0, 2.0]), RiskCode.CALC_FAILURE),
        (lambda: mean([1e308, 1e308]), RiskCode.CALC_FAILURE),
        (lambda: mean([True, 1.0]), RiskCode.CALC_FAILURE),
    ],
    ids=[
        "mean-empty",
        "variance-empty",
        "M64-nan-in-mean",
        "inf-in-variance",
        "nan-in-covariance",
        "covariance-lengths",
        "M64-nan-in-returns",
        "zero-price",
        "negative-price",
        "nan-in-correlation",
        "overflow",
        "bool-is-not-a-number",
    ],
)
def test_vt01_a_kernel_never_returns_a_number_it_cannot_stand_behind(
    call: object, code: RiskCode
) -> None:
    assert callable(call)
    with pytest.raises(StatsError) as caught:
        call()
    assert _code(caught) is code


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.1, "0.100000000000"),
        (0.0, "0E-12"),
        (-0.0, "0E-12"),
        (1.25e-12, "1E-12"),  # the float is a hair below 1.25E-12: nearest is 1E-12
        (2.5e-12, "2E-12"),
        (-0.0183, "-0.018300000000"),
        (12345.678, "12345.678000000000"),
    ],
)
def test_vt01_quantize_ratio_rounds_the_exact_float_half_even_at_1e_12(
    value: float, text: str
) -> None:
    got = quantize_ratio(value)
    assert str(got) == text
    exact = Fraction(value) / Fraction(RATIO_QUANTUM)
    assert Fraction(got) == round(exact) * Fraction(RATIO_QUANTUM)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 1e300], ids=str)
def test_vt01_quantize_ratio_refuses_what_has_no_decimal(value: float) -> None:
    with pytest.raises(StatsError) as caught:
        quantize_ratio(value)
    assert _code(caught) is RiskCode.CALC_FAILURE


KERNEL_HASH: Final = "d85241ea898d3077683b8605c966c71d312fd0fc4952a400faa562abed0e5e3f"
"""The SHA-256 of the hex floats of the kernels on the captured BTCUSDT and ETHUSDT 1h closes
(first measured on the laptop and in the Linux gate, 2026-10-17): the same bits everywhere."""


def test_vt01_the_kernel_hash_is_pinned() -> None:
    btc = [float(bar.close) for bar in fixture_bars("BTCUSDT", "1h")]
    eth = [float(bar.close) for bar in fixture_bars("ETHUSDT", "1h")]
    rb, re_ = simple_returns(btc), simple_returns(eth)
    hours = [(bar.open_time_ms // 3_600_000) % 24 for bar in fixture_bars("BTCUSDT", "1h")[1:]]
    values = [*rb, mean(rb), variance(rb), covariance(rb, re_), *seasonal_profile(rb, hours)]
    digest = hashlib.sha256("|".join(value.hex() for value in values).encode("ascii"))
    assert digest.hexdigest() == KERNEL_HASH


# ---------------------------------------------------------------------------------------------
# Seasonal profile
# ---------------------------------------------------------------------------------------------


def test_vt01_seasonal_profile_shrinks_each_hour_toward_one_with_n0_30() -> None:
    # Two returns per hour; hour 0 moves 2 %, every other hour 1 %. By hand: m = 54e-4 / 48,
    # ratio 32/9 and 8/9, shrunk (2 x ratio + 30) / 32: 167/144 and 143/144, which average 1.
    hours = [hour for hour in range(24) for _ in range(2)]
    returns = [0.02 if hour == 0 else 0.01 for hour in hours]
    profile = seasonal_profile(returns, hours)
    assert len(profile) == 24
    assert abs(profile[0] - 167 / 144) < 1e-12
    assert all(abs(value - 143 / 144) < 1e-12 for value in profile[1:])
    without_shrinkage = seasonal_profile(returns, hours, shrinkage=1)
    assert without_shrinkage[0] > profile[0]


def test_seasonal_profile_of_a_series_that_does_not_move_is_flat() -> None:
    assert seasonal_profile([0.0] * 5, [0, 1, 2, 3, 4]) == (1.0,) * 24


@pytest.mark.parametrize(
    ("returns", "hours", "code"),
    [
        ([], [], RiskCode.STATS_UNAVAILABLE),
        ([0.01], [24], RiskCode.CALC_FAILURE),
        ([0.01], [-1], RiskCode.CALC_FAILURE),
        ([0.01, 0.02], [1], RiskCode.CALC_FAILURE),
    ],
)
def test_seasonal_profile_refuses_bad_hours(
    returns: list[float], hours: list[int], code: RiskCode
) -> None:
    with pytest.raises(StatsError) as caught:
        seasonal_profile(returns, hours)
    assert _code(caught) is code


# ---------------------------------------------------------------------------------------------
# VT-05: the series gates
# ---------------------------------------------------------------------------------------------

BTC_1H: Final = fixture_bars("BTCUSDT", "1h")


def _quality(bars: tuple[Candle, ...], **kwargs: object) -> VolQuality:
    completeness = kwargs.get("completeness", completeness_of(bars) if bars else None)
    clock = kwargs.get("clock", CLOCK)
    assert isinstance(clock, BarClock)
    assert completeness is None or not isinstance(completeness, str)
    return series_quality(bars, completeness=completeness, clock=clock, method=METHOD)  # type: ignore[arg-type]


def _flatten(bars: tuple[Candle, ...], count: int) -> tuple[Candle, ...]:
    """The last ``count`` bars made zero-range (four prices equal to the close)."""
    head, tail = bars[: len(bars) - count], bars[len(bars) - count :]
    flat = tuple(
        dataclasses.replace(bar, open=bar.close, high=bar.close, low=bar.close) for bar in tail
    )
    return head + flat


def test_vt05_the_captured_series_passes_every_gate() -> None:
    assert len(BTC_1H) == 498
    assert _quality(BTC_1H) is VolQuality.OK


def test_vt05_m72_premium_and_mark_bars_are_not_prices() -> None:
    for kind in (CandleKind.PREMIUM, CandleKind.MARK, CandleKind.INDEX):
        bars = (*BTC_1H[:-1], dataclasses.replace(BTC_1H[-1], kind=kind))
        assert _quality(bars) is VolQuality.UNRELIABLE


def test_vt05_m70_a_forming_bar_makes_the_series_incomplete() -> None:
    forming = fixture_bars("BTCUSDT", "1h", forming=True)
    assert forming[-1].closed is False
    assert _quality(forming, completeness=completeness_of(forming[:-1])) is VolQuality.INCOMPLETE
    claimed = (*BTC_1H, dataclasses.replace(forming[-1], closed=True))
    assert _quality(claimed, completeness=completeness_of(BTC_1H)) is VolQuality.INCOMPLETE


def test_vt05_a_gap_or_an_unknown_or_incomplete_store_is_incomplete() -> None:
    gap = BTC_1H[:200] + BTC_1H[201:]
    assert _quality(gap) is VolQuality.INCOMPLETE
    assert _quality(BTC_1H, completeness=None) is VolQuality.INCOMPLETE
    store = completeness_of(BTC_1H, incomplete=True)
    assert _quality(BTC_1H, completeness=store) is VolQuality.INCOMPLETE


def test_vt05_m63_fewer_bars_than_the_minimum_are_insufficient() -> None:
    assert _quality(BTC_1H[-LOWERED_BARS:]) is VolQuality.OK
    assert _quality(BTC_1H[-(LOWERED_BARS - 1) :]) is VolQuality.INSUFFICIENT
    registry = series_quality(
        BTC_1H,
        completeness=completeness_of(BTC_1H),
        clock=CLOCK,
        method=stats_method({"risk.inv.min_1h_bars": 720}),
    )
    assert registry is VolQuality.INSUFFICIENT


def test_vt05_the_seed_and_warm_up_need_193_bars_whatever_the_minimum() -> None:
    method = stats_method({"risk.inv.min_1h_bars": 10})
    for count, quality in ((193, VolQuality.OK), (192, VolQuality.INSUFFICIENT)):
        bars = BTC_1H[-count:]
        got = series_quality(bars, completeness=completeness_of(bars), clock=CLOCK, method=method)
        assert got is quality


def test_vt05_a_series_that_stopped_before_the_last_closed_bar_is_stale() -> None:
    later = BarClock(exchange_now_ms=NOW_MS + 3_600_000, uncertainty_ms=0)
    assert _quality(BTC_1H, clock=later) is VolQuality.STALE


def _premium(bar: Candle) -> Candle:
    return dataclasses.replace(bar, kind=CandleKind.PREMIUM)


def test_vt05_more_than_a_fifth_of_zero_range_bars_in_the_last_168_is_unreliable() -> None:
    assert _quality(_flatten(BTC_1H, 33)) is VolQuality.OK  # 33 / 168 = 0.196
    assert _quality(_flatten(BTC_1H, 34)) is VolQuality.UNRELIABLE  # 34 / 168 = 0.202


def test_vt05_a_zero_range_share_exactly_at_the_limit_is_reliable() -> None:
    # 42 / 168 is exactly a quarter: at the limit is allowed, one bar more is not
    quarter = stats_method({"risk.inv.max_zero_range_share": "0.25"})
    for count, quality in ((42, VolQuality.OK), (43, VolQuality.UNRELIABLE)):
        bars = _flatten(BTC_1H, count)
        got = series_quality(bars, completeness=completeness_of(bars), clock=CLOCK, method=quarter)
        assert got is quality


@pytest.mark.parametrize(
    ("transform", "quality"),
    [
        (lambda bars: bars[-479:], VolQuality.INSUFFICIENT),
        (lambda bars: (*bars[:-1], _premium(bars[-1])), VolQuality.UNRELIABLE),
        (lambda bars: bars[:-1], VolQuality.STALE),
    ],
    ids=["insufficient", "premium", "stale"],
)  # fmt: skip
def test_vt05_m73_an_estimate_that_is_not_ok_carries_no_sigma(
    transform: object, quality: VolQuality
) -> None:
    assert callable(transform)
    bars = transform(BTC_1H)
    estimate = vol_estimate(
        series_of("BTCUSDT", bars_1h=bars, completeness=completeness_of(bars)),
        clock=CLOCK,
        method=METHOD,
    )
    assert estimate.quality is quality
    assert estimate.sigma_now is None
    assert estimate.sigma_ref is None
    assert estimate.sigma_1h is None
    assert estimate.sigma_1d is None
    assert estimate.code is RiskCode.STATS_UNAVAILABLE


def test_vt05_m73_no_daily_reading_is_insufficient_never_a_default_sigma() -> None:
    # 193 bars pass the gates (the minimum lowered to 10), but the only bar after the warm-up
    # closes at 05:00, not at a UTC day close: there is no reading, so no sigma_ref.
    method = stats_method({"risk.inv.min_1h_bars": 10})
    bars = BTC_1H[-193:]
    assert (
        series_quality(bars, completeness=completeness_of(bars), clock=CLOCK, method=method)
        is VolQuality.OK
    )
    estimate = vol_estimate(
        series_of("BTCUSDT", bars_1h=bars, completeness=completeness_of(bars)),
        clock=CLOCK,
        method=method,
    )
    assert estimate.quality is VolQuality.INSUFFICIENT
    assert estimate.sigma_now is None
    assert estimate.sigma_ref is None
    assert estimate.readings == 0
    longer = BTC_1H[-200:]
    assert (
        vol_estimate(
            series_of("BTCUSDT", bars_1h=longer, completeness=completeness_of(longer)),
            clock=CLOCK,
            method=method,
        ).readings
        == 1
    )


def test_vt05_the_daily_series_has_its_own_gates() -> None:
    daily = fixture_bars("BTCUSDT", "1d")
    cases = [
        (daily[-20:], VolQuality.INSUFFICIENT),
        (daily[:-1], VolQuality.STALE),
        (daily[:100] + daily[101:], VolQuality.INCOMPLETE),
        (
            (*daily[:-1], dataclasses.replace(daily[-1], kind=CandleKind.MARK)),
            VolQuality.UNRELIABLE,
        ),
    ]
    for bars, quality in cases:
        estimate = vol_estimate(series_of("BTCUSDT", bars_1d=bars), clock=CLOCK, method=METHOD)
        assert estimate.quality is quality
        assert estimate.sigma_now is None
    assert (
        vol_estimate(series_of("BTCUSDT", bars_1d=daily[-21:]), clock=CLOCK, method=METHOD).quality
        is VolQuality.OK
    )


# ---------------------------------------------------------------------------------------------
# VT-07: the forming bar
# ---------------------------------------------------------------------------------------------


def test_vt07_the_forming_bar_never_reaches_a_number() -> None:
    forming = fixture_bars("BTCUSDT", "1h", forming=True)
    last = forming[-1]
    answers = set()
    for close in ("1", "82000", "999999"):
        price = Decimal(close)
        wild = dataclasses.replace(last, open=price, high=price, low=price, close=price)
        series = series_of(
            "BTCUSDT", bars_1h=(*forming[:-1], wild), completeness=completeness_of(forming[:-1])
        )
        estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
        answers.add((estimate.quality, estimate.sigma_now))
    assert answers == {(VolQuality.INCOMPLETE, None)}
    daily = fixture_bars("BTCUSDT", "1d", forming=True)
    assert daily[-1].closed is False
    with pytest.raises(StatsError) as caught:
        stress_move(series_of("BTCUSDT", bars_1d=daily), LONG, clock=CLOCK, method=METHOD)
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE


# ---------------------------------------------------------------------------------------------
# Volatility: the oracle on synthetic series, the floors
# ---------------------------------------------------------------------------------------------


def _wave(count: int, scale: str, period: int = 7) -> list[Decimal]:
    """A deterministic price path: steps of ``scale`` x (k mod period - 3) around 100."""
    step = Decimal(scale)
    prices, level = [], Decimal(100)
    for index in range(count):
        level += step * ((index * 5) % period - 3)
        prices.append(level)
    return prices


def _synthetic_series(
    hourly_scale: str, daily_scale: str, family: ContractFamily = ContractFamily.CRYPTO_PERPETUAL
) -> CoinSeries:
    hourly = synthetic_bars("XYZUSDT", H1, _wave(500, hourly_scale), last_open_ms=LAST_1H_OPEN)
    daily = synthetic_bars("XYZUSDT", D1, _wave(60, daily_scale), last_open_ms=LAST_1D_OPEN)
    underlying = (
        UnderlyingKind.EQUITY if family is ContractFamily.TRADIFI_PERPETUAL else UnderlyingKind.COIN
    )
    return CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=family,
        underlying=underlying,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly),
    )


def test_vol_estimate_agrees_with_the_plan_oracle_on_a_synthetic_series() -> None:
    series = _synthetic_series("0.2", "1.5")
    estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
    oracle = oracle_vol(
        series.bars_1h,
        series.bars_1d,
        lam_h=0.5 ** (1 / 24),
        lam_d=0.94,
        floor=0.005,
        reference_days=30,
    )
    assert estimate.quality is VolQuality.OK
    assert estimate.sigma_1h is not None
    assert estimate.sigma_1d is not None
    assert estimate.sigma_now is not None
    assert estimate.sigma_ref is not None
    assert abs(float(estimate.sigma_1h) - oracle.sigma_1h) < 1e-12
    assert abs(float(estimate.sigma_1d) - oracle.sigma_1d) < 1e-12
    assert abs(float(estimate.sigma_ref) - oracle.sigma_ref) < 1e-12
    assert estimate.sigma_now == max(estimate.sigma_1h, estimate.sigma_1d)
    assert estimate.readings == oracle.readings
    assert not estimate.floored


@pytest.mark.parametrize(
    ("family", "floor"),
    [
        (ContractFamily.CRYPTO_PERPETUAL, Decimal("0.005")),
        (ContractFamily.COIN_M_PERPETUAL, Decimal("0.005")),
        (ContractFamily.TRADIFI_PERPETUAL, Decimal("0.003")),
    ],
)
def test_m71_a_quiet_series_gets_the_family_floor(family: ContractFamily, floor: Decimal) -> None:
    estimate = vol_estimate(
        _synthetic_series("0.0001", "0.0001", family), clock=CLOCK, method=METHOD
    )
    assert estimate.quality is VolQuality.OK
    assert estimate.sigma_1h is not None
    assert estimate.sigma_1h < floor
    assert estimate.sigma_now == floor
    assert estimate.sigma_ref == floor
    assert estimate.floored
    assert estimate.sigma_floor == floor == sigma_floor(family, METHOD)


def test_sigma_ref_is_the_median_of_the_newest_readings() -> None:
    # 700 wild hours, then 800 calm ones: more than 30 daily readings, the wild ones the oldest
    wild = _wave(700, "1.0")
    calm = [wild[-1] + (price - 100) for price in _wave(800, "0.02")]
    hourly = synthetic_bars("XYZUSDT", H1, wild + calm, last_open_ms=LAST_1H_OPEN)
    daily = synthetic_bars("XYZUSDT", D1, _wave(70, "0.0001"), last_open_ms=LAST_1D_OPEN)
    series = CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        underlying=UnderlyingKind.COIN,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly),
    )
    estimate = vol_estimate(series, clock=CLOCK, method=METHOD)
    oracle = oracle_vol(
        hourly, daily, lam_h=0.5 ** (1 / 24), lam_d=0.94, floor=0.005, reference_days=30
    )
    every = oracle_vol(
        hourly, daily, lam_h=0.5 ** (1 / 24), lam_d=0.94, floor=0.005, reference_days=10**6
    )
    assert every.readings > 50
    assert estimate.readings == oracle.readings == 30
    assert estimate.sigma_ref is not None
    assert abs(float(estimate.sigma_ref) - oracle.sigma_ref) < 1e-12
    assert oracle.sigma_ref < every.sigma_ref  # the old wild readings are left out


def test_sigma_floor_refuses_the_unknown_family() -> None:
    with pytest.raises(ValueError, match="known family"):
        sigma_floor(ContractFamily.UNKNOWN, METHOD)


def test_coin_series_refuses_bars_of_another_instrument() -> None:
    eth = fixture_bars("ETHUSDT", "1h")
    with pytest.raises(ValueError, match="Candles of BTCUSDT"):
        series_of("BTCUSDT", bars_1h=eth, completeness=completeness_of(BTC_1H))
    with pytest.raises(ValueError, match="1h bars"):
        series_of("BTCUSDT", bars_1h=fixture_bars("BTCUSDT", "1d"), completeness=None)
    with pytest.raises(ValueError, match="describes"):
        series_of("BTCUSDT", completeness=completeness_of(eth))
    with pytest.raises(ValueError, match="coin key"):
        series_of("BTCUSDT", coin="btc")


# ---------------------------------------------------------------------------------------------
# Correlation and clusters: the CR cases
# ---------------------------------------------------------------------------------------------


def test_pair_correlation_and_beta_goldens() -> None:
    xs = [0.01, -0.02, 0.03, 0.0]
    assert pair_correlation(xs, [2 * x for x in xs]) == pytest.approx(1.0, abs=1e-15)
    assert pair_correlation(xs, [-3 * x for x in xs]) == pytest.approx(-1.0, abs=1e-15)
    assert pair_correlation(xs, [0.5] * 4) is None
    assert pair_correlation([0.01], [0.02]) is None
    assert beta([2 * x for x in xs], xs) == pytest.approx(2.0, abs=1e-15)
    assert beta(xs, [0.0] * 4) is None
    with pytest.raises(StatsError):
        pair_correlation(xs, xs[:3])


def _mirrored(
    symbol: str, sign: int, family: ContractFamily, underlying: UnderlyingKind
) -> CoinSeries:
    """A series whose returns are ``sign`` x the wave's returns (prices rebuilt from them)."""

    def path(count: int, step: str) -> list[Decimal]:
        wave = _wave(count, step)
        base = Decimal(100)
        prices, level = [], Decimal(1000)
        for price in wave:
            level = level * (1 + sign * (price - base) / Decimal(1000))
            base = price
            prices.append(level.quantize(Decimal("0.0001")))
        return prices

    hourly = synthetic_bars(symbol, H1, path(500, "0.2"), last_open_ms=LAST_1H_OPEN)
    daily = synthetic_bars(symbol, D1, path(200, "1"), last_open_ms=LAST_1D_OPEN)
    return CoinSeries(
        coin=symbol.removesuffix("USDT"),
        key=InstrumentKey(ContractVenue.USD_M, symbol),
        family=family,
        underlying=underlying,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly),
    )


def test_cr_rho_used_takes_the_absolute_value_of_a_negative_correlation() -> None:
    up = _mirrored("UPUSDT", 1, ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN)
    down = _mirrored("DNUSDT", -1, ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.EQUITY)
    xs, ys = (simple_returns([float(bar.close) for bar in series.bars_1d]) for series in (up, down))
    assert pair_correlation(xs, ys) is not None
    assert pair_correlation(xs, ys) < -0.99  # type: ignore[operator]
    value = rho_used(up, down, clock=CLOCK, method=METHOD)
    assert value > Decimal("0.99")  # |rho|, never rho (which would fall to the 0.5 across groups)


def test_cr_a_window_with_exactly_its_minimum_of_returns_is_measured() -> None:
    btc, xau = series_of("BTCUSDT"), series_of("XAUUSDT")
    hourly = len(aligned_returns(btc.bars_1h, xau.bars_1h, timeframe=H1, window=720)[0])
    daily = len(aligned_returns(btc.bars_1d, xau.bars_1d, timeframe=D1, window=180)[0])

    def value(extra_1h: int, extra_1d: int) -> Decimal:
        method = stats_method(
            {
                "risk.inv.corr_1h_min_bars": hourly + extra_1h,
                "risk.inv.corr_1d_min_bars": daily + extra_1d,
            }
        )
        return rho_used(btc, xau, clock=CLOCK, method=method)

    # both windows measured: |rho| of gold and bitcoin, below the 0.5 of a missing pair
    assert value(0, 0) < Decimal("0.5")
    # one return short of a minimum: that window is missing, the 0.5 across groups joins
    assert value(1, 0) == Decimal("0.5")
    assert value(0, 1) == Decimal("0.5")


def test_cr_a_bar_not_flagged_closed_makes_its_window_missing() -> None:
    btc, eth = series_of("BTCUSDT"), series_of("ETHUSDT")
    measured = rho_used(btc, eth, clock=CLOCK, method=METHOD)
    assert measured < Decimal(1)
    bars = list(btc.bars_1h)
    bars[-10] = dataclasses.replace(bars[-10], closed=False)  # an old bar, not the newest
    flagged = series_of("BTCUSDT", bars_1h=tuple(bars))
    assert rho_used(flagged, eth, clock=CLOCK, method=METHOD) == Decimal(1)


def test_cr02_the_same_coin_is_one_bet_with_rho_one() -> None:
    btc, perp = series_of("BTCUSDT"), series_of("BTCUSD_PERP")
    assert rho_used(btc, perp, clock=CLOCK, method=METHOD) == Decimal(1)
    with pytest.raises(ValueError, match="one statistics series per coin"):
        correlation_matrix([btc, perp], clock=CLOCK, method=METHOD)
    matrix = correlation_matrix([btc, series_of("ETHUSDT")], clock=CLOCK, method=METHOD)
    assert matrix.rho("BTC", "BTC") == Decimal(1)


def test_cr05_a_missing_rho_is_one_within_a_group_and_a_half_across() -> None:
    young = series_of(
        "SOLUSDT",
        bars_1h=fixture_bars("SOLUSDT", "1h")[-100:],
        bars_1d=fixture_bars("SOLUSDT", "1d")[-30:],
        completeness=completeness_of(fixture_bars("SOLUSDT", "1h")[-100:]),
    )
    assert rho_used(young, series_of("BTCUSDT"), clock=CLOCK, method=METHOD) == Decimal(1)
    assert rho_used(young, series_of("XAUUSDT"), clock=CLOCK, method=METHOD) == Decimal("0.5")
    # One window missing: the measured |rho| and the missing value both join the maximum.
    daily_only = series_of(
        "SOLUSDT",
        bars_1h=fixture_bars("SOLUSDT", "1h")[-100:],
        completeness=completeness_of(fixture_bars("SOLUSDT", "1h")[-100:]),
    )
    assert rho_used(daily_only, series_of("BTCUSDT"), clock=CLOCK, method=METHOD) == Decimal(1)
    across = rho_used(daily_only, series_of("XAUUSDT"), clock=CLOCK, method=METHOD)
    assert across >= Decimal("0.5")


def test_cr05_an_unusable_series_counts_as_missing() -> None:
    forming = fixture_bars("SOLUSDT", "1h", forming=True)
    broken = series_of("SOLUSDT", bars_1h=forming, completeness=completeness_of(forming[:-1]))
    assert rho_used(broken, series_of("XAUUSDT"), clock=CLOCK, method=METHOD) >= Decimal("0.5")
    assert rho_used(broken, series_of("BTCUSDT"), clock=CLOCK, method=METHOD) == Decimal(1)


def test_correlation_groups() -> None:
    crypto = (
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.COIN_M_DELIVERY,
    )
    assert {correlation_group(family, UnderlyingKind.COIN) for family in crypto} == {"CRYPTO"}
    tradfi = ContractFamily.TRADIFI_PERPETUAL
    assert correlation_group(tradfi, UnderlyingKind.EQUITY) != correlation_group(
        tradfi, UnderlyingKind.COMMODITY
    )
    with pytest.raises(ValueError, match="known family"):
        correlation_group(ContractFamily.UNKNOWN, UnderlyingKind.COIN)


CRYPTO_AND_TRADFI: Final = tuple(symbol for symbol in SYMBOLS if symbol != "BTCUSD_PERP")


def test_cr01_the_matrix_and_the_clusters_do_not_depend_on_the_input_order() -> None:
    series = [series_of(symbol) for symbol in CRYPTO_AND_TRADFI]
    first = correlation_matrix(series, clock=CLOCK, method=METHOD)
    expected = clusters(first, threshold=METHOD.cluster_rho)
    assert expected == (("AVAX", "BTC", "ETH", "SOL"), ("TSLA",), ("XAU",))
    for order in list(permutations(series))[::97]:
        matrix = correlation_matrix(list(order), clock=CLOCK, method=METHOD)
        assert matrix == first
        assert clusters(matrix, threshold=METHOD.cluster_rho) == expected


def test_clusters_join_at_the_threshold_and_not_below() -> None:
    values = {
        ("A", "B"): Decimal("0.60"),
        ("A", "C"): Decimal("0.599999999999"),
        ("B", "C"): Decimal(0),
    }
    matrix = CorrelationMatrix(
        coins=("A", "B", "C"), groups={"A": "G", "B": "G", "C": "G"}, values=values
    )
    assert clusters(matrix, threshold=Decimal("0.60")) == (("A", "B"), ("C",))
    with pytest.raises(StatsError) as caught:
        matrix.rho("A", "Z")
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE
    with pytest.raises(ValueError, match="every pair"):
        CorrelationMatrix(coins=("A", "B"), groups={"A": "G", "B": "G"}, values={})


# ---------------------------------------------------------------------------------------------
# Scenarios and CVaR
# ---------------------------------------------------------------------------------------------


def _one_coin_set(moves: Sequence[str]) -> ScenarioSet:
    return ScenarioSet(
        coins=("BTC",),
        days=tuple(LAST_1D_OPEN - (len(moves) - 1 - t) * 86_400_000 for t in range(len(moves))),
        moves=tuple((Decimal(move),) for move in moves),
        sigmas={"BTC": Decimal("0.02")},
        short_history=(),
    )


MINUS_FIVE_TO_FOUR: Final = tuple(str(Decimal(value) / 100) for value in range(-5, 5))


@pytest.mark.parametrize(("alpha", "expected", "k"), [("0.8", "4.5", 2), ("0.95", "5", 1)])
def test_cv01_golden_cvar_on_minus_five_to_four(alpha: str, expected: str, k: int) -> None:
    result = portfolio_cvar(
        _one_coin_set(MINUS_FIVE_TO_FOUR), {"BTC": Decimal(100)}, alpha=Decimal(alpha)
    )
    assert result.cvar == Decimal(expected)
    assert result.k == k  # ceil(10 x (1 - alpha)); floor would give 1 and 0
    assert result.window == 10
    assert result.components == {"BTC": Decimal(expected).quantize(MONEY_QUANTUM)}


def test_cv01_m62_the_tail_is_the_loss_side_for_a_short_too() -> None:
    result = portfolio_cvar(
        _one_coin_set(MINUS_FIVE_TO_FOUR), {"BTC": Decimal(-100)}, alpha=Decimal("0.8")
    )
    assert result.cvar == Decimal("3.5")  # the short loses on the +4 and +3 days


def test_cv01_ties_are_broken_by_the_earlier_day() -> None:
    sets = _one_coin_set(["-0.01", "-0.03", "0.02", "-0.03"])
    result = portfolio_cvar(sets, {"BTC": Decimal(1)}, alpha=Decimal("0.75"))
    assert result.k == 1
    assert result.tail_days == (sets.days[1],)


def test_cv01_fhs_golden_on_the_captured_book_uses_k_ceil() -> None:
    series = [series_of(symbol) for symbol in CRYPTO_AND_TRADFI]
    sigmas = {s.coin: vol_estimate(s, clock=CLOCK, method=METHOD).sigma_now for s in series}
    scenarios = fhs_scenarios(series, sigmas, clock=CLOCK, method=METHOD)  # type: ignore[arg-type]
    assert scenarios.coins == ("AVAX", "BTC", "ETH", "SOL", "XAU")
    assert scenarios.short_history == ("TSLA",)
    window = len(scenarios.days)
    assert window == 287  # XAUUSDT's 308 closed days: 307 returns less the 20-day seed
    exposures = {"BTC": Decimal(10_000), "ETH": Decimal(-4_000), "XAU": Decimal(3_000)}
    result = portfolio_cvar(scenarios, exposures, alpha=METHOD.cvar_alpha)
    assert result.k == 8  # ceil(287 x 0.025) = ceil(7.175); floor would be 7
    index = {coin: i for i, coin in enumerate(scenarios.coins)}
    losses = [
        -sum((Fraction(n) * Fraction(row[index[c]]) for c, n in exposures.items()), Fraction(0))
        for row in scenarios.moves
    ]
    expected = oracle_cvar(losses, scenarios.days, Fraction(METHOD.cvar_alpha))
    assert Fraction(result.cvar) == ceil_quantum(expected, MONEY_QUANTUM)
    total = sum((Fraction(value) for value in result.components.values()), Fraction(0))
    assert abs(total - expected) <= len(exposures) * Fraction(MONEY_QUANTUM)


def test_fhs_scenario_uses_the_sigma_known_the_day_before() -> None:
    closes = [Decimal(100)] * 0 + _wave(40, "0.5")
    closes[-1] = closes[-2] / 2  # a -50 % day
    bars = synthetic_bars("XYZUSDT", D1, closes, last_open_ms=LAST_1D_OPEN)
    hourly = synthetic_bars("XYZUSDT", H1, _wave(500, "0.2"), last_open_ms=LAST_1H_OPEN)
    series = CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        underlying=UnderlyingKind.COIN,
        bars_1h=hourly,
        bars_1d=bars,
        completeness_1h=completeness_of(hourly),
    )
    method = stats_method({"risk.inv.cvar_min_days": 1})
    scenarios = fhs_scenarios([series], {"XYZ": Decimal("0.02")}, clock=CLOCK, method=method)
    returns = [float(b.close) / float(a.close) - 1 for a, b in pairwise(bars)]
    level = math.fsum(r * r for r in returns[:20]) / 20
    expected = []
    for value in returns[20:]:
        z = value / math.sqrt(level)  # plan R5: sigma_(t-1) as it is, no floor
        expected.append(max(-0.99, z * 0.02))
        level = 0.94 * level + 0.06 * value * value
    got = [float(row[0]) for row in scenarios.moves]
    assert len(got) == len(expected) == 19
    assert all(abs(a - b) < 1e-12 for a, b in zip(got, expected, strict=True))
    large = fhs_scenarios([series], {"XYZ": Decimal(1)}, clock=CLOCK, method=method)
    assert large.moves[-1][0] == Decimal("-0.99")


def _daily_series(closes: Sequence[Decimal]) -> CoinSeries:
    bars = synthetic_bars("XYZUSDT", D1, closes, last_open_ms=LAST_1D_OPEN)
    hourly = synthetic_bars("XYZUSDT", H1, _wave(500, "0.2"), last_open_ms=LAST_1H_OPEN)
    return CoinSeries(
        coin="XYZ",
        key=InstrumentKey(ContractVenue.USD_M, "XYZUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        underlying=UnderlyingKind.COIN,
        bars_1h=hourly,
        bars_1d=bars,
        completeness_1h=completeness_of(hourly),
    )


def test_fhs_a_jump_after_a_calm_spell_is_scaled_by_the_calm_sigma_not_a_floor() -> None:
    # review A-math F4: 299 calm days of +-0.05 % then -5 %: sigma_(t-1) is about 0.0005, far below
    # the 0.005 crypto floor; the plan's z = r / sigma_(t-1) gives the -99 % scenario, a floored
    # denominator would give about -20 %
    closes, price = [], Decimal(100)
    for index in range(299):
        price = price * (Decimal("1.0005") if index % 2 == 0 else Decimal("0.9995"))
        closes.append(price.quantize(Decimal("0.00000001")))
    closes.append((closes[-1] * Decimal("0.95")).quantize(Decimal("0.00000001")))
    series = _daily_series(closes)
    method = stats_method({"risk.inv.cvar_min_days": 1})
    scenarios = fhs_scenarios([series], {"XYZ": Decimal("0.02")}, clock=CLOCK, method=method)
    returns = [float(b) / float(a) - 1 for a, b in pairwise(closes)]
    level = math.fsum(r * r for r in returns[:20]) / 20
    for value in returns[20:-1]:
        level = 0.94 * level + 0.06 * value * value
    assert math.sqrt(level) < 0.005
    oracle = max(-0.99, returns[-1] / math.sqrt(level) * 0.02)
    assert oracle == -0.99
    assert scenarios.moves[-1][0] == Decimal("-0.99")


def test_fhs_a_zero_sigma_known_the_day_before_is_a_calc_failure() -> None:
    # 22 flat days seed a zero EWMA variance: the next day has no z (never a ZeroDivisionError)
    closes = [Decimal(100)] * 22 + _wave(10, "0.5")
    series = _daily_series(closes)
    method = stats_method({"risk.inv.cvar_min_days": 1})
    with pytest.raises(StatsError, match="zero") as caught:
        fhs_scenarios([series], {"XYZ": Decimal("0.02")}, clock=CLOCK, method=method)
    assert _code(caught) is RiskCode.CALC_FAILURE


def test_fhs_keeps_the_newest_days_of_its_window() -> None:
    btc = series_of("BTCUSDT")
    method = stats_method({"risk.inv.cvar_max_days": 300})
    scenarios = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=method)
    assert len(scenarios.days) == 300
    assert scenarios.days[-1] == btc.bars_1d[-1].open_time_ms
    assert list(scenarios.days) == [bar.open_time_ms for bar in btc.bars_1d[-300:]]


def test_fhs_a_coin_with_exactly_the_minimum_days_has_full_history() -> None:
    btc = series_of("BTCUSDT")
    days = len(btc.bars_1d) - 21  # the 1d EWMA is seeded on 20 returns
    exact = stats_method({"risk.inv.cvar_min_days": days})
    scenarios = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=exact)
    assert (scenarios.coins, scenarios.short_history, len(scenarios.days)) == (("BTC",), (), days)
    one_more = stats_method({"risk.inv.cvar_min_days": days + 1})
    short = fhs_scenarios([btc], {"BTC": Decimal("0.02")}, clock=CLOCK, method=one_more)
    assert (short.coins, short.short_history) == ((), ("BTC",))


def test_fhs_scenarios_refuse_what_they_cannot_use() -> None:
    btc = series_of("BTCUSDT")
    with pytest.raises(StatsError) as caught:
        fhs_scenarios([btc], {}, clock=CLOCK, method=METHOD)
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE
    gap = fixture_bars("BTCUSDT", "1d")
    broken = series_of("BTCUSDT", bars_1d=gap[:50] + gap[51:])
    with pytest.raises(StatsError) as caught:
        fhs_scenarios([broken], {"BTC": Decimal("0.02")}, clock=CLOCK, method=METHOD)
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE
    with pytest.raises(ValueError, match="one statistics series per coin"):
        fhs_scenarios(
            [btc, series_of("BTCUSD_PERP")], {"BTC": Decimal("0.02")}, clock=CLOCK, method=METHOD
        )


def test_the_scenario_set_hash_names_its_content() -> None:
    first = _one_coin_set(MINUS_FIVE_TO_FOUR)
    again = _one_coin_set(MINUS_FIVE_TO_FOUR)
    assert first.scenario_set_hash == again.scenario_set_hash
    changed = _one_coin_set((*MINUS_FIVE_TO_FOUR[:-1], "0.041"))
    assert changed.scenario_set_hash != first.scenario_set_hash
    assert first.content()["v"] == 1
    with pytest.raises(ValueError, match="one finite move"):
        ScenarioSet(
            coins=("A",), days=(1,), moves=((),), sigmas={"A": Decimal(1)}, short_history=()
        )
    with pytest.raises(ValueError, match="sigma above zero"):
        ScenarioSet(coins=("A",), days=(), moves=(), sigmas={}, short_history=())
    with pytest.raises(ValueError, match="rise strictly"):
        ScenarioSet(coins=(), days=(2, 1), moves=((), ()), sigmas={}, short_history=())


def test_portfolio_cvar_refuses_an_unknown_coin_and_a_bad_alpha() -> None:
    sets = _one_coin_set(MINUS_FIVE_TO_FOUR)
    with pytest.raises(StatsError) as caught:
        portfolio_cvar(sets, {"ETH": Decimal(1)}, alpha=Decimal("0.975"))
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE
    for alpha in (Decimal(1), Decimal(0)):
        with pytest.raises(StatsError) as caught:
            portfolio_cvar(sets, {"BTC": Decimal(1)}, alpha=alpha)
        assert _code(caught) is RiskCode.CALC_FAILURE
    assert portfolio_cvar(sets, {"ETH": Decimal(0)}, alpha=Decimal("0.975")).cvar == 0


def _captured_model() -> tuple[ScenarioSet, CorrelationMatrix]:
    series = [series_of(symbol) for symbol in CRYPTO_AND_TRADFI]
    sigmas = {s.coin: vol_estimate(s, clock=CLOCK, method=METHOD).sigma_now for s in series}
    scenarios = fhs_scenarios(series, sigmas, clock=CLOCK, method=METHOD)  # type: ignore[arg-type]
    return scenarios, correlation_matrix(series, clock=CLOCK, method=METHOD)


SCENARIOS, MATRIX = _captured_model()


def test_cv06_a_short_history_coin_adds_its_normal_tail_at_rho_one() -> None:
    exposures = {"BTC": Decimal(10_000), "TSLA": Decimal(-2_000)}
    used = cvar_used(SCENARIOS, MATRIX, exposures, method=METHOD)
    sigma_tsla = Fraction(SCENARIOS.sigmas["TSLA"])
    assert Fraction(used.addon) == ceil_quantum(NORMAL_CVAR * 2_000 * sigma_tsla, MONEY_QUANTUM)
    sigma_btc = Fraction(SCENARIOS.sigmas["BTC"])
    assert Fraction(used.normal_floor) == ceil_quantum(
        NORMAL_CVAR * 10_000 * sigma_btc, MONEY_QUANTUM
    )
    exact = max(Fraction(used.fhs.cvar), Fraction(used.normal_floor)) + Fraction(used.addon)
    assert abs(Fraction(used.used) - exact) <= 2 * Fraction(MONEY_QUANTUM)
    alone = cvar_used(SCENARIOS, MATRIX, {"BTC": Decimal(10_000)}, method=METHOD)
    assert alone.addon == 0
    assert used.used > alone.used


def test_the_normal_floor_gives_no_hedge_credit() -> None:
    same = cvar_used(
        SCENARIOS, MATRIX, {"BTC": Decimal(5_000), "ETH": Decimal(5_000)}, method=METHOD
    )
    hedged = cvar_used(
        SCENARIOS, MATRIX, {"BTC": Decimal(5_000), "ETH": Decimal(-5_000)}, method=METHOD
    )
    assert same.normal_floor == hedged.normal_floor
    rho = Fraction(MATRIX.rho("BTC", "ETH"))
    a = 5_000 * Fraction(SCENARIOS.sigmas["BTC"])
    b = 5_000 * Fraction(SCENARIOS.sigmas["ETH"])
    spread = a * a + b * b + 2 * rho * a * b
    floor = NORMAL_CVAR * Fraction(math.sqrt(spread))
    assert abs(Fraction(same.normal_floor) - floor) < Fraction(1, 10**6)


def test_cv07_cvar_used_is_positively_homogeneous() -> None:
    book = {
        "BTC": Decimal(7_000),
        "ETH": Decimal(-3_000),
        "XAU": Decimal(2_500),
        "TSLA": Decimal(900),
    }
    base = cvar_used(SCENARIOS, MATRIX, book, method=METHOD)
    for factor in (2, 3, 10):
        scaled = cvar_used(
            SCENARIOS, MATRIX, {c: n * factor for c, n in book.items()}, method=METHOD
        )
        assert abs(Fraction(scaled.used) - factor * Fraction(base.used)) <= (factor + 2) * Fraction(
            MONEY_QUANTUM
        )


def test_cvar_used_refuses_an_unknown_coin_and_an_alpha_without_a_multiplier() -> None:
    with pytest.raises(StatsError) as caught:
        cvar_used(SCENARIOS, MATRIX, {"DOGE": Decimal(1)}, method=METHOD)
    assert _code(caught) is RiskCode.STATS_UNAVAILABLE
    with pytest.raises(StatsError) as caught:
        cvar_used(
            SCENARIOS,
            MATRIX,
            {"BTC": Decimal(1)},
            method=stats_method({"risk.inv.cvar_alpha": "0.99"}),
        )
    assert _code(caught) is RiskCode.CALC_FAILURE


def test_cv02_the_bisection_is_maximal_within_one_step() -> None:
    model = CvarModel(SCENARIOS, MATRIX, METHOD)
    book = {"BTC": Decimal(10_000), "TSLA": Decimal(1_000)}
    budget = Decimal(1_500)
    step = Decimal("0.01")
    candidate = CvarCandidate(
        coin="SOL", side=LONG, unit_notional=Decimal("150.25"), step=step, upper=Decimal(500)
    )
    quantity = max_add_under_cvar(model, book, candidate, budget=budget)
    assert Decimal(0) < quantity < Decimal(500)
    assert quantity % step == 0

    def used(amount: Decimal) -> Decimal:
        total = {**book, "SOL": amount * candidate.unit_notional}
        return cvar_used(SCENARIOS, MATRIX, total, method=METHOD).used

    assert used(quantity) <= budget < used(quantity + step)


def test_cv02_the_answer_is_the_feasible_end_floored_to_the_step() -> None:
    # One coin, one loss day of -50 %: cvar_used is 0.5 x the notional (the normal floor is
    # 1.4 x 2.3378 x 0.01 of it), 1,000,000 per unit. A budget one quantum below 7 units puts the
    # boundary 1E-14 below 7, closer than the 40th halving of [0, 14]: the infeasible end stays
    # at 7 while the feasible end approaches it, and only the feasible end floors to 6.
    one = ScenarioSet(
        coins=("AAA",),
        days=(LAST_1D_OPEN - 86_400_000, LAST_1D_OPEN),
        moves=((Decimal("-0.5"),), (Decimal("0.1"),)),
        sigmas={"AAA": Decimal("0.01")},
        short_history=(),
    )
    model = CvarModel(
        one, CorrelationMatrix(coins=("AAA",), groups={"AAA": "G"}, values={}), METHOD
    )
    candidate = CvarCandidate(
        coin="AAA",
        side=LONG,
        unit_notional=Decimal(2_000_000),
        step=Decimal(1),
        upper=Decimal(14),
    )
    assert max_add_under_cvar(model, {}, candidate, budget=Decimal("6999999.99999999")) == 6
    assert max_add_under_cvar(model, {}, candidate, budget=Decimal(7_000_000)) == 7


def test_cv02_the_bisection_edges() -> None:
    model = CvarModel(SCENARIOS, MATRIX, METHOD)
    book = {"BTC": Decimal(10_000)}
    over = cvar_used(SCENARIOS, MATRIX, book, method=METHOD).used - Decimal(1)
    sol = CvarCandidate(
        coin="SOL", side=SHORT, unit_notional=Decimal(150), step=Decimal("0.1"), upper=Decimal(3)
    )
    assert max_add_under_cvar(model, book, sol, budget=over) == 0
    assert max_add_under_cvar(model, book, sol, budget=Decimal(10**9)) == Decimal("3.0")
    zero = dataclasses.replace(sol, upper=Decimal(0))
    assert max_add_under_cvar(model, {}, zero, budget=Decimal(1)) == 0
    for bad in (
        dataclasses.replace(sol, step=Decimal(0)),
        dataclasses.replace(sol, side=PositionDirection.FLAT),
    ):
        with pytest.raises(ValueError, match="LONG or SHORT"):
            max_add_under_cvar(model, book, bad, budget=Decimal(1))


# ---------------------------------------------------------------------------------------------
# Stress
# ---------------------------------------------------------------------------------------------


def test_the_crash_table_holds_the_three_days() -> None:
    assert set(CRASH_DAYS) == {"2025-10-10", "2020-03-12", "2021-05-19"}
    assert CRASH_DAYS["2025-10-10"]["AVAX"] == Decimal("0.703")
    assert crash_move("BTC") == Decimal("0.452")  # 2020-03-12 beats 0.165 and 0.331
    assert crash_move("ETH") == Decimal("0.585")  # 2021-05-19 beats 0.221 and 0.512
    assert crash_move("SOL") == Decimal("0.360")
    assert crash_move("XAU") is None


def _calm(symbol: str, coin: str) -> CoinSeries:
    hourly = synthetic_bars(symbol, H1, _wave(500, "0.01"), last_open_ms=LAST_1H_OPEN)
    calm = synthetic_bars(symbol, D1, _wave(60, "0.01"), last_open_ms=LAST_1D_OPEN)
    return series_of(
        symbol, bars_1h=hourly, bars_1d=calm, completeness=completeness_of(hourly), coin=coin
    )


def test_cv04_the_crash_constant_is_present_even_on_a_calm_window() -> None:
    btc = _calm("BTCUSDT", "BTC")
    assert worst_adverse_move(btc.bars_1d, LONG, window=499) < Decimal("0.01")  # type: ignore[operator]
    for side in (LONG, SHORT):
        assert stress_move(btc, side, clock=CLOCK, method=METHOD) == Decimal("0.452")
    sol = _calm("SOLUSDT", "SOL")
    assert stress_move(sol, SHORT, clock=CLOCK, method=METHOD) == Decimal("0.360")
    other = _calm("SOLUSDT", "NEW")
    assert stress_move(other, LONG, clock=CLOCK, method=METHOD) == Decimal("0.30")


@pytest.mark.parametrize(
    ("symbol", "long", "short"),
    [
        ("BTCUSDT", "0.165018222675", "0.140712062239"),
        ("ETHUSDT", "0.221224830102", "0.218934849513"),
        ("SOLUSDT", "0.360144927537", "0.167025725511"),
        ("AVAXUSDT", "0.702791287799", "0.240521760332"),
        ("XAUUSDT", "0.128973762101", "0.087011719694"),
    ],
)
def test_the_worst_adverse_move_of_the_captured_window(symbol: str, long: str, short: str) -> None:
    # LIVE cross-check: the techniques investigation of 2026-10-15 measured BTC 0.165, ETH 0.221,
    # SOL 0.360, AVAX 0.703 and XAU 0.129 (long) on the same bars.
    daily = fixture_bars(symbol, "1d")
    assert worst_adverse_move(daily, LONG, window=499) == Decimal(long)
    assert worst_adverse_move(daily, SHORT, window=499) == Decimal(short)
    rows = daily[-3:]
    by_hand = max(1 - Fraction(b.low) / Fraction(a.close) for a, b in pairwise(rows))
    assert Fraction(worst_adverse_move(rows, LONG, window=499)) == ceil_quantum(  # type: ignore[arg-type]
        max(by_hand, Fraction(0)), RATIO_QUANTUM
    )
    assert worst_adverse_move(daily[:1], LONG, window=499) is None


def test_the_worst_adverse_move_keeps_the_newest_window_only() -> None:
    closes = [Decimal(100), Decimal(50)] + [Decimal(50)] * 8  # the crash is the oldest pair
    daily = synthetic_bars("XYZUSDT", D1, closes, last_open_ms=LAST_1D_OPEN)
    assert worst_adverse_move(daily, LONG, window=3) == Decimal(0)
    assert worst_adverse_move(daily, LONG, window=9) == Decimal("0.5")


def test_stress_move_takes_the_largest_of_window_crash_and_floor() -> None:
    assert stress_move(series_of("SOLUSDT"), LONG, clock=CLOCK, method=METHOD) == Decimal(
        "0.360144927537"
    )
    assert stress_move(series_of("XAUUSDT"), LONG, clock=CLOCK, method=METHOD) == Decimal(
        "0.128973762101"
    )
    assert stress_move(series_of("XAUUSDT"), SHORT, clock=CLOCK, method=METHOD) == Decimal("0.10")
    assert stress_move(series_of("TSLAUSDT"), LONG, clock=CLOCK, method=METHOD) == Decimal("0.12")


@pytest.mark.parametrize(
    ("family", "underlying", "floor"),
    [
        (ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.COIN, "0.30"),
        (ContractFamily.CRYPTO_PERPETUAL, UnderlyingKind.INDEX, "0.30"),
        (ContractFamily.QUARTERLY_DELIVERY, UnderlyingKind.COIN, "0.30"),
        (ContractFamily.COIN_M_DELIVERY, UnderlyingKind.COIN, "0.30"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.EQUITY, "0.12"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.HK_EQUITY, "0.12"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.KR_EQUITY, "0.12"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.CN_EQUITY, "0.12"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.COMMODITY, "0.10"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.FX, "0.10"),
        (ContractFamily.TRADIFI_PERPETUAL, UnderlyingKind.PREMARKET, "0.30"),
    ],
)
def test_stress_floors_by_family_and_underlying(
    family: ContractFamily, underlying: UnderlyingKind, floor: str
) -> None:
    assert stress_floor(family, underlying, METHOD) == Decimal(floor)


def test_stress_floor_refuses_what_it_cannot_place() -> None:
    with pytest.raises(ValueError, match="known family"):
        stress_floor(ContractFamily.UNKNOWN, UnderlyingKind.COIN, METHOD)
    for underlying in (UnderlyingKind.COIN, UnderlyingKind.UNKNOWN, UnderlyingKind.INDEX):
        with pytest.raises(ValueError, match="TradFi underlying"):
            stress_floor(ContractFamily.TRADIFI_PERPETUAL, underlying, METHOD)


def _position(**changes: object) -> StressPosition:
    base = StressPosition(
        notional=Decimal(10_000),
        move=Decimal("0.452"),
        margin_type=MarginType.ISOLATED,
        leverage=5,
        fees=Decimal(5),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, "2005"),  # min(4520, 10000 / 5) + 5: the posted margin bounds the loss
        ({"leverage": 1}, "4525"),
        ({"leverage": 3}, "3338.33333334"),  # 10000 / 3 rounded up, plus 5
        ({"margin_type": MarginType.CROSSED}, "4525"),
        ({"move": Decimal("0.1"), "fees": Decimal("0.123456789")}, "1000.12345679"),
    ],
)
def test_position_stress_loss_goldens(changes: dict[str, object], expected: str) -> None:
    assert position_stress_loss(_position(**changes)) == Decimal(expected)


def test_stress_loss_sums_the_positions_and_refuses_bad_ones() -> None:
    positions = [_position(), _position(margin_type=MarginType.CROSSED, notional=Decimal(1))]
    assert stress_loss(positions) == Decimal(2005) + Decimal("5.452")
    assert stress_loss([]) == 0
    for changes in (
        {"notional": Decimal(-1)},
        {"leverage": 0},
        {"margin_type": MarginType.UNKNOWN},
        {"fees": Decimal("NaN")},
    ):
        with pytest.raises(ValueError):  # noqa: PT011 - each refusal has its own message
            position_stress_loss(_position(**changes))


# ---------------------------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------------------------


def test_a_hostile_global_decimal_context_changes_nothing() -> None:
    book = {"BTC": Decimal(7_000), "ETH": Decimal(-3_000), "TSLA": Decimal(900)}
    series = series_of("BTCUSDT")
    before = (
        vol_estimate(series, clock=CLOCK, method=METHOD),
        cvar_used(SCENARIOS, MATRIX, book, method=METHOD),
        stress_move(series, LONG, clock=CLOCK, method=METHOD),
        quantize_ratio(0.0123456789),
    )
    with localcontext() as hostile:
        hostile.prec = 5
        hostile.rounding = ROUND_UP
        after = (
            vol_estimate(series, clock=CLOCK, method=METHOD),
            cvar_used(SCENARIOS, MATRIX, book, method=METHOD),
            stress_move(series, LONG, clock=CLOCK, method=METHOD),
            quantize_ratio(0.0123456789),
        )
    assert before == after


def test_make_bar_builds_a_valid_candle() -> None:
    bar = make_bar("BTCUSDT", H1, LAST_1H_OPEN, ("1", "2", "1", "2"))
    assert bar.closed
