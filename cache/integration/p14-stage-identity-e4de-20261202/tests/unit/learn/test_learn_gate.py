"""LE10 (learn_gate): paired statistic, grid variants, robustness, the S1 and S2 verdicts.

Every expected number is computed here with fractions.Fraction or an own Decimal context
(PLAN section 8: oracles never use the product helpers). Each control runs the subject on a
concrete input and has a neighbouring input, or a named mutant, that turns it RED.

Round 6: every S1 and S2 verdict names its pre-registration hash and variant, and the S2
producer refuses an S1 verdict of another one; the S1 discovery reads the e-LOND threshold
ELondBudget.advance reads, quantize(ln(next_threshold)), checked at j = 1..5. The j where the
round-5 threshold ln(1/alpha_j) differs (j = 2: 4.094344562262 against ln 60 = 4.094344562222)
was derived from LEARN_CTX (prec 34, half even) and OUTPUT_QUANTUM (1e-12) by an arithmetic aid
that imports no product code. These tests are UNRUN-PENDING-LINUX (lesson 82).
"""

import ast
import inspect
from collections.abc import Callable, Sequence
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from functools import cache
from typing import Any, Final

import pytest
from pydantic import ValidationError

import trader_domain.learn_gate as gate_module
from trader_domain.brain_pack import RegimeBucket
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import EvidenceSnapshot, ParamSpec
from trader_domain.learn_gate import (
    DAY_NS,
    ROBUSTNESS_ORDER,
    ChangePoint,
    ExclusionReason,
    GatePolicy,
    GateRefusal,
    GridPoint,
    LoosenEvidence,
    PairedEpisode,
    PaperRefusal,
    PaperVerdict,
    RobustnessName,
    RobustnessReport,
    SlippageEvidence,
    StudyVerdict,
    evaluate_paper_stage,
    evaluate_study,
    next_variants,
    paired_d,
    paired_x,
    robustness,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_vocab import Direction

D = Decimal
F = Fraction
ORACLE_CTX: Final = Context(prec=60, rounding=ROUND_HALF_EVEN)
TOLERANCE: Final = D("1e-9")
QUANTUM: Final = D("1e-12")
"""learn_stats.OUTPUT_QUANTUM as the source writes it; the oracles quantize half even to it."""
QUANTUM_FRACTION: Final = F(1, 10**12)
PREREG_HASH: Final = "9a" * 32
"""The pre-registration every S1 and S2 verdict of these tests names (DATA, never derived)."""
VARIANT: Final = "rv_" + "1" * 26
"""The registered variant those verdicts measured (the new rule version test_learn_admission's
candidates create)."""
OTHER_VARIANT: Final = "rv_" + "2" * 26
SYMBOLS: Final = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT")
UP: Final = RegimeBucket.UP_NORMAL
RANGE: Final = RegimeBucket.RANGE_NORMAL
STUDY_SIZE: Final = 120
# Paired difference of slot i is PERIOD_D[i // 30]: every symbol and UTC day of the healthy
# study sees each value equally often, so no key concentrates the gains.
PERIOD_D: Final = (D("1.5"), D("1.0"), D("-0.5"), D("1.0"))
CHAMPION_R: Final = D("0.25")
CENTRES: Final = (D("0.1"), D("0.2"))
LONG_MEAN: Final = D("0.5")
RECENT_MEAN: Final = D("0.4")
POLICY_VALUES: Final[dict[str, Any]] = {
    "policy_hash": "ab" * 32,
    "fdr_alpha": D("0.10"),
    "lambda_cap": D("0.75"),
    "clip_r": D(3),
    "s1_min_obs": 100,
    "s1_min_symbols": 5,
    "s1_min_regimes": 2,
    "s1_min_per_regime": 20,
    "s1_min_days": 3,
    "step_rel_max": D("0.20"),
    "grid_steps": 1,
    "concentration_symbol": D("0.20"),
    "concentration_day": D("0.25"),
    "trim": D("0.05"),
    "max_excluded_share": D("0.30"),
    "stress_multiple": D(2),
    "s2_min_trades": 50,
    "s2_min_n_eff": 40,
    "s2_min_days": 2,
    "s2_cs_alpha": D("0.05"),
    "s2_cs_lower_floor": D("-0.05"),
    "s2_slippage_multiple": D("1.5"),
    "s2_frequency_band": D("0.5"),
}


def policy(**changes: Any) -> GatePolicy:
    return GatePolicy(**(POLICY_VALUES | changes))


def grid(value: str = "0.5", lo: str = "0", hi: str = "1", step: str = "0.1") -> GridPoint:
    """The new parameter value on its grid; the default is an interior point (two neighbours)."""
    return GridPoint(
        spec=ParamSpec(
            name="entry.z_min",
            lo=D(lo),
            hi=D(hi),
            grid_step=D(step),
            default=D(lo),
            direction_when_raised=Direction.TIGHTEN,
            frequency_proxy=False,
        ),
        value=D(value),
    )


INTERIOR: Final = grid()
NO_ESTIMATE: Final = D(0)


def slot(
    index: int,
    *,
    symbol: str,
    day: int,
    d: Decimal,
    champion: Decimal = CHAMPION_R,
    exclusion: ExclusionReason | None = None,
) -> PairedEpisode:
    return PairedEpisode(
        episode_ref=f"ep-{index:04d}",
        at_ns=day * DAY_NS + index,
        symbol=symbol,
        regime_bucket=UP,
        cluster_id=f"cl-{index:04d}",
        r_variant=d + champion,
        r_champion=champion,
        exclusion=exclusion,
    )


def study(
    *,
    symbols: int = 6,
    days: int = 5,
    regime: Callable[[int], RegimeBucket | str] = lambda i: (UP, RANGE)[i % 2],
    cluster: Callable[[int], str | None] = lambda _: None,
    champion: Decimal = CHAMPION_R,
    d: Callable[[int], Decimal] = lambda i: PERIOD_D[i // 30],
) -> list[PairedEpisode]:
    return [
        slot(i, symbol=SYMBOLS[i % symbols], day=i % days, d=d(i), champion=champion).model_copy(
            update={"regime_bucket": regime(i), "cluster_id": cluster(i) or f"cl-{i:04d}"}
        )
        for i in range(STUDY_SIZE)
    ]


def verdict(  # noqa: PLR0913 - every evaluate_study input stays an explicit keyword
    episodes: Sequence[PairedEpisode],
    *,
    gate: GatePolicy | None = None,
    budget: ELondBudget | None = None,
    overlap_lags: int | None = 0,
    centres: Sequence[Decimal | None] | None = CENTRES,
    long_mean: Decimal | None = LONG_MEAN,
    recent_mean: Decimal | None = RECENT_MEAN,
    prereg_hash: str = PREREG_HASH,
    variant_ref: str = VARIANT,
    **cell: Any,
) -> StudyVerdict:
    """``cell`` may set grid_point, change_point or estimate_share of the LoosenEvidence."""
    evidence = {
        "grid_point": INTERIOR,
        "neighbour_centres": None if centres is None else tuple(centres),
        "long_mean": long_mean,
        "recent_mean": recent_mean,
        "change_point": None,
        "estimate_share": NO_ESTIMATE,
    } | cell
    return evaluate_study(
        episodes,
        policy=gate or policy(),
        budget=budget or ELondBudget(alpha=D("0.10")),
        overlap_lags=overlap_lags,
        evidence=LoosenEvidence(**evidence),
        prereg_hash=prereg_hash,
        variant_ref=variant_ref,
    )


# --- oracles (Fraction, or Decimal at 60 digits; none of the product helpers) -------------------


def canonical(episodes: Sequence[PairedEpisode]) -> list[PairedEpisode]:
    return sorted(
        (item for item in episodes if item.exclusion is None),
        key=lambda item: (item.at_ns, item.episode_ref),
    )


def oracle_d(item: PairedEpisode, clip: int = 3) -> Fraction:
    assert item.r_variant is not None
    assert item.r_champion is not None
    return max(F(-clip), min(F(clip), F(item.r_variant) - F(item.r_champion)))


def oracle_log_e(xs: Sequence[Fraction], alpha: Fraction, cap: Decimal) -> Decimal:
    """PLAN 5.5: log E = sum lambda_i (x_i - 1/2) - sum v_i psi_E(lambda_i)."""
    with localcontext(ORACLE_CTX):
        level = (D(2) * D(alpha.denominator) / D(alpha.numerator)).ln()
        total = residual = log_e = D(0)
        for t, fraction in enumerate(xs, 1):
            x = D(fraction.numerator) / D(fraction.denominator)
            mean_before = (D("0.5") + total) / t
            variance_before = (D("0.25") + residual) / t
            lam = min(cap, (2 * level / (variance_before * t * D(t + 1).ln())).sqrt())
            psi = (-(1 - lam).ln() - lam) / 4
            log_e += lam * (x - D("0.5")) - 4 * (x - mean_before) ** 2 * psi
            total += x
            residual += (x - (D("0.5") + total) / (t + 1)) ** 2
        return log_e


def oracle_design_effect(values: Sequence[Fraction], clusters: Sequence[str]) -> Fraction:
    n = len(values)
    mean = sum(values, F(0)) / n
    sums: dict[str, Fraction] = {}
    for value, key in zip(values, clusters, strict=True):
        sums[key] = sums.get(key, F(0)) + value - mean
    g = len(sums)
    between = sum((x * x for x in sums.values()), F(0))
    within = sum(((x - mean) ** 2 for x in values), F(0))
    return max(F(1), F(g, g - 1) * F(n - 1, n) * between / within)


def oracle_own_lcb(own: Sequence[Fraction], effective: Fraction) -> Decimal:
    n = len(own)
    mean = sum(own, F(0)) / n
    variance = sum(((x - mean) ** 2 for x in own), F(0)) / (n - 1) / effective
    with localcontext(ORACLE_CTX):
        error = (D(variance.numerator) / D(variance.denominator)).sqrt()
        return D(mean.numerator) / D(mean.denominator) - D("1.2816") * error


def decimal_of(value: Fraction) -> Decimal:
    with localcontext(ORACLE_CTX):
        return D(value.numerator) / D(value.denominator)


def oracle_threshold(j: int) -> Fraction:
    """PLAN 5.5 e-LOND with no earlier discovery: 1/alpha_j = j (j + 1)/alpha at alpha 0.10,
    rounded UP to the quantum (an e-LOND threshold never undershoots its exact level)."""
    scaled = F(j * (j + 1)) / F(1, 10) / QUANTUM_FRACTION
    return F(-(-scaled.numerator // scaled.denominator)) * QUANTUM_FRACTION


def oracle_floored_level(j: int) -> Fraction:
    """alpha_j = alpha/(j (j + 1)) rounded DOWN to the quantum (never overspends alpha)."""
    scaled = F(1, 10) / (j * (j + 1)) / QUANTUM_FRACTION
    return F(scaled.numerator // scaled.denominator) * QUANTUM_FRACTION


def oracle_log(value: Fraction) -> Decimal:
    """ln(value) at 60 digits, rounded half even to the quantum."""
    with localcontext(ORACLE_CTX):
        return (D(value.numerator) / D(value.denominator)).ln().quantize(QUANTUM)


LN_60: Final = D("4.094344562222")
"""oracle_log(60): the e-LOND discovery threshold at j = 2 (next_threshold exactly 60)."""
LN_INVERSE_FLOORED_LEVEL_2: Final = D("4.094344562262")
"""oracle_log(1/alpha_2) with alpha_2 = 0.016666666666: the round-5 threshold, 40 quanta up."""


# --- GatePolicy ---------------------------------------------------------------------------------


@pytest.mark.parametrize("missing", sorted(POLICY_VALUES))
def test_policy_has_no_default_for_any_threshold(missing: str) -> None:
    values = {key: value for key, value in POLICY_VALUES.items() if key != missing}
    with pytest.raises(ValidationError, match=missing):
        GatePolicy(**values)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("fdr_alpha", D(0)),
        ("fdr_alpha", D(1)),
        ("lambda_cap", D(1)),
        ("clip_r", D(0)),
        ("s1_min_obs", 0),
        ("s1_min_obs", D(100)),
        ("grid_steps", 0),
        ("step_rel_max", D(0)),
        ("concentration_symbol", D("1.1")),
        ("trim", D(1)),
        ("max_excluded_share", D("-0.1")),
        ("stress_multiple", D("0.5")),
        ("policy_hash", "xyz"),
        ("clip_r", 3),
    ],
)
def test_policy_refuses_a_threshold_outside_its_domain(name: str, value: object) -> None:
    assert policy().clip_r == D(3)
    with pytest.raises(ValidationError):
        policy(**{name: value})


# --- paired statistic ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("variant", "champion", "clip", "d", "x"),
    [
        ("0", "0", "3", F(0), F(1, 2)),
        ("1", "0", "3", F(1), F(2, 3)),
        ("1.5", "0", "3", F(3, 2), F(3, 4)),
        ("0", "1.5", "3", F(-3, 2), F(1, 4)),
        ("3", "0", "3", F(3), F(1)),
        ("5", "0", "3", F(3), F(1)),
        ("2", "-2", "3", F(3), F(1)),
        ("-5", "1", "3", F(-3), F(0)),
        ("0.7", "0.9", "3", F(-1, 5), F(7, 15)),
        ("1", "0", "2", F(1), F(3, 4)),
        ("2.5", "0", "2", F(2), F(1)),
    ],
)
def test_paired_x_clips_the_difference_and_maps_it_onto_the_unit_interval(
    variant: str, champion: str, clip: str, d: Fraction, x: Fraction
) -> None:
    got_d = paired_d(D(variant), D(champion), clip_r=D(clip))
    got_x = paired_x(D(variant), D(champion), clip_r=D(clip))
    assert F(got_d) == d
    assert abs(F(got_x) - x) <= F(1, 10**33)
    assert 0 <= got_x <= 1
    if x.denominator in (1, 2, 4):
        assert F(got_x) == x


@pytest.mark.parametrize("clip", [D(0), D(-3)])
def test_paired_x_refuses_a_clip_that_is_not_positive(clip: Decimal) -> None:
    with pytest.raises(ValueError, match="clip must be positive"):
        paired_x(D(1), D(0), clip_r=clip)


@pytest.mark.parametrize("bad", [1.0, 1, "1", D("NaN"), D("Infinity"), None])
def test_paired_x_takes_native_finite_decimals_only(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        paired_x(bad, D(0), clip_r=D(3))
    with pytest.raises((TypeError, ValueError)):
        paired_x(D(0), bad, clip_r=D(3))


# --- next_variants ------------------------------------------------------------------------------


def spec(lo: str, hi: str, step: str = "0.1", default: str | None = None) -> ParamSpec:
    return ParamSpec(
        name="entry.z_min",
        lo=D(lo),
        hi=D(hi),
        grid_step=D(step),
        default=D(default or lo),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=False,
    )


@pytest.mark.parametrize(
    ("bounds", "current", "expected"),
    [
        (("0.5", "2.0"), "1.0", ("0.9", "1.1")),  # interior
        (("0.5", "2.0"), "0.5", ("0.6",)),  # at lo; 0.1 = |0.5|/5 is still allowed
        (("0.5", "2.0"), "2.0", ("1.9",)),  # at hi
        (("0", "1"), "0.5", ("0.4", "0.6")),
        (("0", "1"), "0.4", ()),  # the 20% cap (0.08) is below one grid step
        (("0", "1"), "0.1", ()),
        (("0", "1"), "0", ()),
        (("-2.0", "-0.5"), "-1.0", ("-1.1", "-0.9")),
        (("-2.0", "-0.5"), "-0.5", ("-0.6",)),
        (("1.0", "1.0"), "1.0", ()),
    ],
)
def test_next_variants_goldens(
    bounds: tuple[str, str], current: str, expected: tuple[str, ...]
) -> None:
    got = next_variants(spec(*bounds), D(current), policy=policy())
    assert got == tuple(D(x) for x in expected)


def test_next_variants_equal_the_fraction_oracle_of_the_adapt_cap_on_a_whole_grid() -> None:
    lo, hi, step = F(-1), F(3), F(1, 4)
    grid_spec = spec("-1", "3", "0.25")
    produced = 0
    for index in range(int((hi - lo) / step) + 1):
        current = lo + index * step
        expected = tuple(
            value
            for value in (current - step, current + step)
            if lo <= value <= hi and step <= abs(current) / 5
        )
        got = next_variants(grid_spec, decimal_of(current), policy=policy())
        assert tuple(F(x) for x in got) == expected
        produced += len(got)
    # |current| >= 1.25 on this grid: -1.0 .. 3.0 has 1.25 .. 3.0 (8 values, hi has one side).
    assert produced == 15


def test_next_variants_policy_only_tightens_the_adapt_cap() -> None:
    wide = spec("0.5", "2.0")
    assert next_variants(wide, D("1.0"), policy=policy(step_rel_max=D(1))) == (D("0.9"), D("1.1"))
    assert next_variants(wide, D("0.4") + D("0.1"), policy=policy(step_rel_max=D(1))) == (D("0.6"),)
    assert next_variants(wide, D("1.0"), policy=policy(step_rel_max=D("0.05"))) == ()
    # A looser policy never widens the cap learn_adapt enforces: 0.1 > |0.4| / 5.
    assert next_variants(spec("0", "1"), D("0.4"), policy=policy(step_rel_max=D(1))) == ()
    assert next_variants(wide, D("1.0"), policy=policy(step_rel_max=D("0.1"))) == (
        D("0.9"),
        D("1.1"),
    )
    # Two policy grid steps still give one: learn_adapt refuses a delta above one grid step.
    assert next_variants(wide, D("1.5"), policy=policy(grid_steps=2)) == (D("1.4"), D("1.6"))


@pytest.mark.parametrize("current", ["1.05", "2.1", "0.4", "-1.0"])
def test_next_variants_refuses_a_current_value_off_the_grid(current: str) -> None:
    assert next_variants(spec("0.5", "2.0"), D("1.0"), policy=policy()) != ()
    with pytest.raises(ValueError, match="off its declared grid"):
        next_variants(spec("0.5", "2.0"), D(current), policy=policy())


def test_next_variants_takes_a_native_decimal_only() -> None:
    bad: Any = 1.0
    with pytest.raises(TypeError, match="native Decimal"):
        next_variants(spec("0.5", "2.0"), bad, policy=policy())


# --- robustness ---------------------------------------------------------------------------------

# H40: slot i sits on symbol i % 5 and UTC day i % 4. Slots 0..19 gain +2R and slots 20..39 lose
# 1R, so each symbol holds exactly 20% and each day exactly 25% of the gains (both AT the caps)
# and every day nets +5R.


def h40(
    gain: Callable[[int], Decimal] = lambda _: D(2),
    loss: Callable[[int], Decimal] = lambda _: D(-1),
) -> list[PairedEpisode]:
    return [
        slot(i, symbol=SYMBOLS[i % 5], day=i % 4, d=gain(i) if i < 20 else loss(i))
        for i in range(40)
    ]


def report(
    episodes: Sequence[PairedEpisode],
    *,
    gate: GatePolicy | None = None,
    centres: Sequence[Decimal | None] | None = CENTRES,
    long_mean: Decimal | None = LONG_MEAN,
    recent_mean: Decimal | None = RECENT_MEAN,
    grid_point: GridPoint = INTERIOR,
    change_point: ChangePoint | None = None,
) -> RobustnessReport:
    return robustness(
        episodes,
        policy=gate or policy(),
        neighbour_centres=centres,
        long_mean=long_mean,
        recent_mean=recent_mean,
        grid_point=grid_point,
        change_point=change_point,
    )


def failed(result: RobustnessReport) -> tuple[RobustnessName, ...]:
    assert tuple(check.name for check in result.checks) == ROBUSTNESS_ORDER
    return tuple(check.name for check in result.checks if not check.passed)


def observed(result: RobustnessReport, name: RobustnessName) -> Decimal | None:
    return next(check.observed for check in result.checks if check.name is name)


def test_robustness_healthy_window_passes_every_check_with_its_measured_value() -> None:
    result = report(h40())
    assert failed(result) == ()
    assert result.all_pass is True
    # 2 of the 20 gains are trimmed: (18 x 2 - 20) / 38.
    assert observed(result, RobustnessName.TRIMMED_MEAN) == D("0.421052631579")
    assert observed(result, RobustnessName.SYMBOL_CONCENTRATION) == D("0.2")
    assert observed(result, RobustnessName.DAY_CONCENTRATION) == D("0.25")
    assert observed(result, RobustnessName.HALF_WINDOW_SIGN) == D("0.5")
    assert observed(result, RobustnessName.PLATEAU) == D("0.1")
    assert observed(result, RobustnessName.LONG_RECENT_SIGN) == D("0.4")
    assert observed(result, RobustnessName.EXCLUDED_SHARE) == D(0)


def test_trimmed_mean_fails_alone_when_the_two_largest_gains_carry_the_window() -> None:
    episodes = h40(loss=lambda _: D("-1.9"))
    assert sum(oracle_d(item) for item in episodes) == F(2)  # the untrimmed mean is positive
    result = report(episodes)
    assert failed(result) == (RobustnessName.TRIMMED_MEAN,)
    assert observed(result, RobustnessName.TRIMMED_MEAN) == decimal_of(F(-2, 38)).quantize(
        D("1e-12")
    )
    # Without trimming the same window passes: the check is the trim, not the plain mean.
    assert failed(report(episodes, gate=policy(trim=D(0)))) == ()


def test_trim_removes_floor_of_the_share_and_gains_before_equal_losses() -> None:
    # 40 x 0.074 = 2.96 removes two slots, not three: (18 x 2 - 38) = -2 < 0 < (17 x 2 ...).
    episodes = h40(loss=lambda _: D("-1.9"))
    assert observed(
        report(episodes, gate=policy(trim=D("0.074"))), RobustnessName.TRIMMED_MEAN
    ) == (decimal_of(F(-2, 38)).quantize(D("1e-12")))
    # |d| ties between a gain and a loss drop the gain: 20 x (+2) and 20 x (-2), trim 2 -> -4/38.
    tied = h40(loss=lambda _: D(-2))
    assert observed(report(tied), RobustnessName.TRIMMED_MEAN) == decimal_of(F(-4, 38)).quantize(
        D("1e-12")
    )


def test_symbol_concentration_fails_alone_above_its_cap() -> None:
    # Symbol 0 gains 2.5R on its four slots (one per day): 10/42 of the gains, days stay at 25%.
    result = report(h40(gain=lambda i: D("2.5") if i % 5 == 0 else D(2)))
    assert failed(result) == (RobustnessName.SYMBOL_CONCENTRATION,)
    assert observed(result, RobustnessName.SYMBOL_CONCENTRATION) == D("0.238095238095")
    assert observed(result, RobustnessName.DAY_CONCENTRATION) == D("0.25")


def test_day_concentration_fails_alone_above_its_cap() -> None:
    # Day 0 gains 2.5R on its five slots (one per symbol): 12.5/42.5, symbols stay at 20%.
    result = report(h40(gain=lambda i: D("2.5") if i % 4 == 0 else D(2)))
    assert failed(result) == (RobustnessName.DAY_CONCENTRATION,)
    assert observed(result, RobustnessName.DAY_CONCENTRATION) == D("0.294117647059")
    assert observed(result, RobustnessName.SYMBOL_CONCENTRATION) == D("0.2")


def test_concentration_counts_gains_only_and_fails_unmeasured_without_any_gain() -> None:
    result = report(h40(gain=lambda _: D(-1)))
    assert RobustnessName.SYMBOL_CONCENTRATION in failed(result)
    assert RobustnessName.DAY_CONCENTRATION in failed(result)
    assert observed(result, RobustnessName.SYMBOL_CONCENTRATION) is None
    assert observed(result, RobustnessName.DAY_CONCENTRATION) is None
    # A large LOSS on one symbol does not move the shares of the gains.
    lossy = report(h40(loss=lambda i: D("-1.5") if i % 5 == 0 else D(-1)))
    assert observed(lossy, RobustnessName.SYMBOL_CONCENTRATION) == D("0.2")


def test_half_window_sign_fails_alone_when_the_second_half_loses() -> None:
    # Days 2 and 3 are the second half: their ten losing slots lose 2.5R, so it nets -0.25R.
    episodes = h40(loss=lambda i: D("-2.5") if i % 4 >= 2 else D(-1))
    assert sum(oracle_d(item) for item in episodes) == F(5)
    result = report(episodes)
    assert failed(result) == (RobustnessName.HALF_WINDOW_SIGN,)
    assert observed(result, RobustnessName.HALF_WINDOW_SIGN) == D("-0.25")


def test_half_window_of_one_slot_is_unmeasured() -> None:
    result = report([slot(0, symbol="BTCUSDT", day=0, d=D(1))])
    assert RobustnessName.HALF_WINDOW_SIGN in failed(result)
    assert observed(result, RobustnessName.HALF_WINDOW_SIGN) is None


@pytest.mark.parametrize(
    ("centres", "passes"),
    [
        ((D("0.1"), D("0.2")), True),
        ((D(0), D(0)), True),
        ((D("0.1"), D("-0.000000000001")), False),
        ((D("-0.1"), D("0.2")), False),
        ((D("0.1"), None), False),
        ((None, None), False),
        ((D("0.1"),), False),
        ((D("0.1"), D("0.2"), D("0.3")), False),
        ((), False),
        (None, False),
    ],
)
def test_plateau_needs_both_neighbour_centres_at_or_above_zero(
    centres: Sequence[Decimal | None] | None, passes: bool
) -> None:
    assert failed(report(h40(), centres=centres)) == (() if passes else (RobustnessName.PLATEAU,))


@pytest.mark.parametrize(
    ("long_mean", "recent_mean", "passes"),
    [
        (D("0.5"), D("0.4"), True),
        (D("0.5"), D("0.000000000001"), True),
        (D("0.5"), D("-0.1"), False),
        (D("-0.5"), D("0.1"), False),
        (D(0), D("0.1"), False),
        (D("0.5"), D(0), False),
        (None, D("0.1"), False),
        (D("0.5"), None, False),
        (None, None, False),
    ],
)
def test_long_and_recent_windows_must_be_measured_and_agree_in_sign(
    long_mean: Decimal | None, recent_mean: Decimal | None, passes: bool
) -> None:
    result = report(h40(), long_mean=long_mean, recent_mean=recent_mean)
    assert failed(result) == (() if passes else (RobustnessName.LONG_RECENT_SIGN,))


def excluded_slots(count: int, start: int = 1000) -> list[PairedEpisode]:
    reasons = tuple(ExclusionReason)
    return [
        slot(
            start + i,
            symbol="BTCUSDT",
            day=0,
            d=D(-100),
            exclusion=reasons[i % len(reasons)],
        )
        for i in range(count)
    ]


def test_excluded_share_fails_alone_above_thirty_percent_of_the_window() -> None:
    within = report(h40() + excluded_slots(17))  # 17/57 = 29.8%
    above = report(h40() + excluded_slots(18))  # 18/58 = 31.0%
    assert failed(within) == ()
    assert failed(above) == (RobustnessName.EXCLUDED_SHARE,)
    assert observed(above, RobustnessName.EXCLUDED_SHARE) == D("0.310344827586")
    # The excluded -100R slots feed no other check: every other value is the healthy one.
    assert [check.observed for check in above.checks[:6]] == [
        check.observed for check in report(h40()).checks[:6]
    ]
    # Exactly AT the cap passes: 30 kept, 12 excluded... 12/40 = 30%.
    at_cap = report(h40()[:28] + excluded_slots(12))
    assert observed(at_cap, RobustnessName.EXCLUDED_SHARE) == D("0.3")
    assert RobustnessName.EXCLUDED_SHARE not in failed(at_cap)


def test_a_passed_check_always_carries_its_measurement() -> None:
    healthy = report(h40())
    with pytest.raises(ValidationError, match="unmeasured"):
        type(healthy.checks[0])(name=RobustnessName.PLATEAU, passed=True, observed=None)
    with pytest.raises(ValidationError, match="ordered catalogue"):
        RobustnessReport(checks=healthy.checks[:6])


# --- evaluate_study (S1) ------------------------------------------------------------------------


def test_strong_positive_stream_passes_s1_at_the_first_e_lond_level() -> None:
    episodes = study()
    got = verdict(episodes)
    ordered = canonical(episodes)
    xs = [(oracle_d(item) + 3) / 6 for item in ordered]
    log_e = oracle_log_e(xs, F(1, 20), D("0.75"))
    with localcontext(ORACLE_CTX):
        log_twenty = D(20).ln()
    assert got.passed is True
    assert got.refusals == ()
    assert got.discovered is True
    assert (got.stage, got.j, got.alpha_j, got.threshold) == ("S1", 1, D("0.05"), D(20))
    assert abs(got.log_threshold - log_twenty) <= TOLERANCE
    assert abs(got.log_e - log_e) <= TOLERANCE
    assert got.log_e > got.log_threshold
    assert got.e_value is not None
    assert got.e_value > D(20)
    assert (got.n, got.n_eff, got.own_n_eff) == (STUDY_SIZE, D(STUDY_SIZE), D(STUDY_SIZE))
    own = [F(item.r_variant) for item in ordered if item.r_variant is not None]
    assert got.own_lcb90 is not None
    assert abs(got.own_lcb90 - oracle_own_lcb(own, F(STUDY_SIZE))) <= TOLERANCE
    assert (got.symbols, got.regimes, got.days) == (6, 2, 5)
    assert got.excluded_counts == ()
    assert (got.window_start_ns, got.window_end_ns) == (0, 4 * DAY_NS + 119)
    assert got.policy_hash == "ab" * 32
    assert (got.prereg_hash, got.variant_ref) == (PREREG_HASH, VARIANT)
    # The true mean difference (+0.75R) lies inside the confidence sequence, which excludes 0.
    assert D(0) < got.cs_lower <= D("0.75") <= got.cs_upper
    assert got.robustness.all_pass is True


def test_verdict_numbers_fit_the_evidence_snapshot_record() -> None:
    got = verdict(study() + excluded_slots(7))
    snapshot = EvidenceSnapshot(
        snapshot_id="evs_" + "0" * 26,
        release_id="rel-1",
        n=got.n,
        n_eff=got.n_eff,
        statistic=got.log_e,
        threshold=got.log_threshold,
        e_value=got.e_value,
        alpha_j=got.alpha_j,
        j=got.j,
        cs_lower=got.cs_lower,
        cs_upper=got.cs_upper,
        concentration_report_ref=None,
        excluded_counts=got.excluded_counts,
        window_start_ns=got.window_start_ns,
        window_end_ns=got.window_end_ns,
    )
    assert snapshot.excluded_counts == (
        ("DATA_QUALITY", 2),
        ("INTEGRITY_NOT_CLEAN", 2),
        ("LIQUIDITY_FLOOR", 1),
        ("OWN_IMPACT", 1),
        ("YOUNG_LISTING", 1),
    )
    assert StudyVerdict.from_bytes(got.canonical_bytes()) == got


def test_no_discovery_at_a_later_e_lond_level_and_credit_from_earlier_discoveries() -> None:
    episodes = study()
    late = verdict(episodes, budget=ELondBudget(alpha=D("0.10"), tests=1000))
    with localcontext(ORACLE_CTX):
        bar = (D(1001) * D(1002) * 10).ln()
    # alpha_j = 0.10 / (1001 x 1002): the same evidence (log E about 9.99) no longer crosses.
    assert late.refusals == (GateRefusal.NO_DISCOVERY,)
    assert late.passed is False
    assert late.discovered is False
    assert late.j == 1001
    assert abs(late.log_threshold - bar) <= D("1e-4")
    assert verdict(episodes).log_e < late.log_threshold
    # 1000 earlier discoveries multiply the level by 1001: ln(1002 x 10) = 9.21 is crossed.
    credited = verdict(episodes, budget=ELondBudget(alpha=D("0.10"), tests=1000, discoveries=1000))
    assert credited.refusals == ()
    assert credited.threshold == D(10020)


def test_a_null_stream_is_never_a_discovery() -> None:
    got = verdict(study(d=lambda _: D(0)))
    assert got.discovered is False
    assert GateRefusal.NO_DISCOVERY in got.refusals
    assert got.log_e <= 0
    assert got.passed is False


def test_four_symbols_fail_the_symbol_floor_alone() -> None:
    # 30 slots a period over 4 symbols is 8, 8, 7, 7: the largest share is 4/15, so this
    # caller's concentration cap is 30% and only the symbol floor refuses.
    gate = policy(concentration_symbol=D("0.30"))
    assert verdict(study(symbols=5), gate=gate).refusals == ()
    got = verdict(study(symbols=4), gate=gate)
    assert got.refusals == (GateRefusal.SYMBOLS_BELOW_FLOOR,)
    assert got.symbols == 4


def test_one_regime_bucket_fails_the_regime_floor_alone() -> None:
    got = verdict(study(regime=lambda _: UP))
    assert got.refusals == (GateRefusal.REGIMES_BELOW_FLOOR,)
    assert got.regimes == 1


def test_a_regime_bucket_with_nineteen_slots_does_not_count() -> None:
    at_floor = verdict(study(regime=lambda i: RANGE if i < 20 else UP))
    below = verdict(study(regime=lambda i: RANGE if i < 19 else UP))
    assert (at_floor.refusals, at_floor.regimes) == ((), 2)
    assert (below.refusals, below.regimes) == ((GateRefusal.REGIMES_BELOW_FLOOR,), 1)


def test_the_unknown_regime_never_counts_as_a_bucket() -> None:
    got = verdict(study(regime=lambda i: (UP, "UNKNOWN")[i % 2]))
    assert got.refusals == (GateRefusal.REGIMES_BELOW_FLOOR,)
    assert got.regimes == 1


def test_two_utc_days_fail_the_day_floor_alone() -> None:
    gate = policy(concentration_day=D("0.5"))
    assert verdict(study(days=3), gate=gate).refusals == ()
    got = verdict(study(days=2), gate=gate)
    assert got.refusals == (GateRefusal.DAYS_BELOW_FLOOR,)
    assert got.days == 2


def test_utc_day_is_the_integer_day_of_the_exchange_time() -> None:
    # Slots one nanosecond either side of midnight are two days; the last ns of a day is not.
    def at(index: int, at_ns: int) -> PairedEpisode:
        return slot(index, symbol=SYMBOLS[index % 6], day=0, d=D(1)).model_copy(
            update={"at_ns": at_ns}
        )

    same = verdict([at(i, DAY_NS - 1 - i) for i in range(12)])
    split = verdict([at(i, DAY_NS - 6 + i) for i in range(12)])
    assert (same.days, split.days) == (1, 2)


def test_effective_sample_below_the_floor_fails_alone_although_n_is_above_it() -> None:
    episodes = study(cluster=lambda i: f"pair-{i // 2:03d}")
    ordered = canonical(episodes)
    effective = STUDY_SIZE / oracle_design_effect(
        [oracle_d(item) for item in ordered], [item.cluster_id for item in ordered]
    )
    got = verdict(episodes)
    assert got.refusals == (GateRefusal.N_EFF_BELOW_FLOOR,)
    assert got.n == STUDY_SIZE
    assert got.n_eff is not None
    assert 59 < effective < 60
    assert abs(got.n_eff - decimal_of(effective)) <= TOLERANCE
    own = [F(item.r_variant) for item in ordered if item.r_variant is not None]
    assert got.own_lcb90 is not None
    assert abs(got.own_lcb90 - oracle_own_lcb(own, effective)) <= D("1e-6")
    # A lower caller floor accepts the very same evidence.
    assert verdict(episodes, gate=policy(s1_min_obs=59)).refusals == ()
    assert verdict(episodes, gate=policy(s1_min_obs=60)).refusals == (
        GateRefusal.N_EFF_BELOW_FLOOR,
    )


def test_serial_overlap_shrinks_the_effective_sample() -> None:
    # Runs of thirty equal values are strongly autocorrelated in canonical order.
    independent = verdict(study(days=1), gate=policy(concentration_day=D(1), s1_min_days=1))
    overlapped = verdict(
        study(days=1), gate=policy(concentration_day=D(1), s1_min_days=1), overlap_lags=5
    )
    assert independent.refusals == ()
    assert independent.n_eff == D(STUDY_SIZE)
    assert overlapped.n_eff is not None
    assert overlapped.n_eff < D(40)
    assert GateRefusal.N_EFF_BELOW_FLOOR in overlapped.refusals


def test_unknown_overlap_leaves_the_effective_sample_and_own_bound_unknown() -> None:
    got = verdict(study(), overlap_lags=None)
    assert got.refusals == (GateRefusal.N_EFF_BELOW_FLOOR, GateRefusal.OWN_LCB_BELOW_ZERO)
    assert got.n_eff is None
    assert got.own_n_eff is None
    assert got.own_lcb90 is None
    assert got.discovered is True


def test_one_cluster_leaves_the_effective_sample_unknown() -> None:
    got = verdict(study(cluster=lambda _: "one"))
    assert got.n_eff is None
    assert GateRefusal.N_EFF_BELOW_FLOOR in got.refusals


def test_variant_own_lower_bound_below_zero_fails_alone() -> None:
    # The same paired differences, but the champion (and so the variant) loses 2R a slot more.
    episodes = study(champion=D(-2))
    got = verdict(episodes)
    assert got.refusals == (GateRefusal.OWN_LCB_BELOW_ZERO,)
    assert got.log_e == verdict(study()).log_e
    own = [F(item.r_variant) for item in canonical(episodes) if item.r_variant is not None]
    assert got.own_lcb90 is not None
    assert got.own_lcb90 < 0
    assert abs(got.own_lcb90 - oracle_own_lcb(own, F(STUDY_SIZE))) <= TOLERANCE


def test_own_lower_bound_boundary_is_the_z90_bound_not_the_mean() -> None:
    # Own R = d + c. Mean d is 0.75 and the bound's half width is about 0.0881R (oracle).
    width = oracle_own_lcb([F(x) for x in PERIOD_D] * 30, F(STUDY_SIZE)) - D("0.75")
    assert D("-0.09") < width < D("-0.088")
    inside = verdict(study(champion=D("-0.66")))  # own mean 0.09 > half width
    outside = verdict(study(champion=D("-0.67")))  # own mean 0.08 > 0 but LCB90 < 0
    assert inside.refusals == ()
    assert outside.refusals == (GateRefusal.OWN_LCB_BELOW_ZERO,)


def shock_study(champion: Decimal) -> list[PairedEpisode]:
    """Clusters of eight slots share a +/-0.8R shock that hits BOTH versions.

    d = PERIOD_D[i % 4] sums to zero deviation inside every cluster, so d is unclustered (its
    design effect floors at 1) while the variant's own R carries the whole common shock."""
    return [
        slot(
            i,
            symbol=SYMBOLS[i % 6],
            day=i % 5,
            d=PERIOD_D[i % 4],
            champion=champion + (D("0.8") if (i // 8) % 2 == 0 else D("-0.8")),
        ).model_copy(update={"regime_bucket": (UP, RANGE)[i % 2], "cluster_id": f"cl-{i // 8:03d}"})
        for i in range(STUDY_SIZE)
    ]


def test_own_lower_bound_uses_the_effective_sample_of_the_own_series() -> None:
    # Mutant "own bound at the effective sample of d" passes this window: its LCB90 is +0.075.
    episodes = shock_study(D("-0.6"))
    ordered = canonical(episodes)
    own = [F(item.r_variant) for item in ordered if item.r_variant is not None]
    clusters = [item.cluster_id for item in ordered]
    assert oracle_design_effect([oracle_d(item) for item in ordered], clusters) == 1
    own_effective = STUDY_SIZE / oracle_design_effect(own, clusters)
    assert 26 < own_effective < 27
    assert oracle_own_lcb(own, F(STUDY_SIZE)) > D("0.07")
    expected = oracle_own_lcb(own, own_effective)
    assert expected < D("-0.07")
    got = verdict(episodes)
    assert got.refusals == (GateRefusal.OWN_LCB_BELOW_ZERO,)
    assert got.n_eff == D(STUDY_SIZE)
    assert got.own_n_eff is not None
    assert abs(got.own_n_eff - decimal_of(own_effective)) <= TOLERANCE
    assert got.own_lcb90 is not None
    assert abs(got.own_lcb90 - expected) <= TOLERANCE
    # Neighbour control: 0.1R better a slot, the same dependence passes the floor.
    better = verdict(shock_study(D("-0.5")))
    assert better.refusals == ()
    assert better.own_lcb90 is not None
    assert D(0) < better.own_lcb90 < D("0.05")


def test_own_lower_bound_takes_the_unclipped_net_r_of_a_fat_left_tail() -> None:
    # One slot where both versions lose 60R: d (and so the e-process) is unchanged, but the
    # variant's own net R is -58.5R. Mutant "own R clipped to +/-clip_R" keeps LCB90 at +0.86.
    episodes = study()
    item = episodes[7]
    assert item.r_variant is not None
    assert item.r_champion is not None
    episodes[7] = item.model_copy(
        update={"r_champion": D(-60), "r_variant": D(-60) + item.r_variant - item.r_champion}
    )
    own = [F(row.r_variant) for row in canonical(episodes) if row.r_variant is not None]
    assert min(own) == F("-58.5")
    clipped = [max(F(-3), min(F(3), value)) for value in own]
    assert oracle_own_lcb(clipped, F(STUDY_SIZE)) > D("0.8")
    expected = oracle_own_lcb(own, F(STUDY_SIZE))
    assert expected < D("-0.14")
    got = verdict(episodes)
    assert got.refusals == (GateRefusal.OWN_LCB_BELOW_ZERO,)
    assert got.log_e == verdict(study()).log_e
    assert got.own_lcb90 is not None
    assert abs(got.own_lcb90 - expected) <= TOLERANCE
    # A 40R loss on the same slot still clears the floor: the tail is weighed, not banned.
    episodes[7] = item.model_copy(
        update={"r_champion": D(-40), "r_variant": D(-40) + item.r_variant - item.r_champion}
    )
    assert verdict(episodes).refusals == ()


def test_robustness_failure_refuses_the_study_alone() -> None:
    got = verdict(study(), centres=(D("0.1"), D("-0.1")))
    assert got.refusals == (GateRefusal.ROBUSTNESS_FAILED,)
    assert failed(got.robustness) == (RobustnessName.PLATEAU,)
    assert verdict(study(), centres=None).refusals == (GateRefusal.ROBUSTNESS_FAILED,)
    assert verdict(study(), recent_mean=None).refusals == (GateRefusal.ROBUSTNESS_FAILED,)


def test_excluded_slots_are_counted_by_reason_and_never_move_the_e_process() -> None:
    clean = verdict(study())
    mixed = verdict(study() + excluded_slots(30))
    assert mixed.refusals == ()
    assert mixed.excluded_counts == tuple(sorted((reason.value, 6) for reason in ExclusionReason))
    for name in ("n", "n_eff", "log_e", "e_value", "cs_lower", "cs_upper", "own_lcb90", "days"):
        assert mixed.model_dump()[name] == clean.model_dump()[name], name
    assert mixed.symbols == clean.symbols
    assert mixed.window_start_ns == 0
    assert mixed.window_end_ns == 4 * DAY_NS + 119
    # 60 of 180 slots excluded is above 30%: only the robustness refusal appears.
    flooded = verdict(study() + excluded_slots(60))
    assert flooded.refusals == (GateRefusal.ROBUSTNESS_FAILED,)
    assert failed(flooded.robustness) == (RobustnessName.EXCLUDED_SHARE,)
    assert flooded.log_e == clean.log_e


def test_excluding_the_losing_slots_changes_the_evidence_it_no_longer_feeds() -> None:
    # Positive control of the previous test: an exclusion flag on INCLUDED evidence does move it.
    episodes = study()
    marked = [
        item.model_copy(update={"exclusion": ExclusionReason.DATA_QUALITY})
        if oracle_d(item) < 0
        else item
        for item in episodes
    ]
    got = verdict(marked)
    assert got.n == 90
    assert got.excluded_counts == (("DATA_QUALITY", 30),)
    assert got.log_e > verdict(episodes).log_e


def test_duplicate_episode_slot_is_refused() -> None:
    episodes = study()
    twin = episodes[7].model_copy(update={"at_ns": episodes[7].at_ns + 1})
    assert verdict(episodes).passed is True
    with pytest.raises(ValueError, match="duplicate episode slot"):
        verdict([*episodes, twin])
    with pytest.raises(ValueError, match="duplicate episode slot"):
        verdict([*episodes, twin.model_copy(update={"exclusion": ExclusionReason.OWN_IMPACT})])
    with pytest.raises(ValueError, match="duplicate episode slot"):
        report([*h40(), h40()[3]])


@pytest.mark.parametrize("side", ["r_variant", "r_champion"])
def test_unpaired_episode_slot_is_refused(side: str) -> None:
    episodes = study()
    broken = [*episodes[:50], episodes[50].model_copy(update={side: None}), *episodes[51:]]
    with pytest.raises(ValueError, match="unpaired episode slot"):
        verdict(broken)
    with pytest.raises(ValueError, match="unpaired episode slot"):
        report(broken)
    # The same slot excluded for a recorded reason is counted, not read.
    parked = [
        *episodes[:50],
        episodes[50].model_copy(update={side: None, "exclusion": ExclusionReason.DATA_QUALITY}),
        *episodes[51:],
    ]
    assert verdict(parked).excluded_counts == (("DATA_QUALITY", 1),)


def test_an_empty_study_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one episode slot"):
        verdict([])


def test_a_fully_excluded_study_passes_nothing() -> None:
    got = verdict(excluded_slots(10))
    assert got.n == 0
    assert got.refusals == tuple(GateRefusal)
    assert got.log_e == 0
    assert (got.cs_lower, got.cs_upper) == (D(-3), D(3))


def test_input_order_never_changes_the_verdict() -> None:
    episodes = study() + excluded_slots(9)
    expected = verdict(episodes)
    # 77 is coprime with 129, so index * 77 mod 129 visits every slot once.
    stride = [episodes[index * 77 % len(episodes)] for index in range(len(episodes))]
    assert stride != episodes
    assert sorted(item.episode_ref for item in stride) == sorted(x.episode_ref for x in episodes)
    for shuffled in (stride, episodes[::-1]):
        got = verdict(shuffled)
        assert got == expected
        assert got.canonical_bytes() == expected.canonical_bytes()
    assert report(stride) == report(episodes)


def test_canonical_order_is_time_then_reference() -> None:
    # The SAME slots listed in the same order but observed in reversed exchange time give a
    # different sequential statistic: the order is at_ns, never the caller's listing order.
    gate = policy(concentration_day=D(1), s1_min_days=1)
    listed = study(days=1)
    reversed_time = [
        item.model_copy(update={"at_ns": STUDY_SIZE - 1 - i}) for i, item in enumerate(listed)
    ]
    forward, backward = verdict(listed, gate=gate), verdict(reversed_time, gate=gate)
    xs = [(oracle_d(item) + 3) / 6 for item in listed]
    assert abs(forward.log_e - oracle_log_e(xs, F(1, 20), D("0.75"))) <= TOLERANCE
    assert abs(backward.log_e - oracle_log_e(xs[::-1], F(1, 20), D("0.75"))) <= TOLERANCE
    assert abs(forward.log_e - backward.log_e) > D("0.005")  # measured 0.0097
    # Equal times are ordered by the episode reference.
    tied = [item.model_copy(update={"at_ns": 0}) for item in listed[::-1]]
    assert [item.episode_ref for item in tied][:2] == ["ep-0119", "ep-0118"]
    assert verdict(tied, gate=gate).log_e == forward.log_e


def test_budget_must_be_the_policy_fdr_budget_and_is_only_read() -> None:
    budget = ELondBudget(alpha=D("0.10"), tests=3, discoveries=1)
    got = verdict(study(), budget=budget)
    # alpha_j = 0.10 x (1 + 1) / (4 x 5) = 0.01, threshold 100.
    assert (got.j, got.alpha_j, got.threshold) == (4, D("0.01"), D(100))
    assert (budget.tests, budget.discoveries) == (3, 1)
    with pytest.raises(ValueError, match="policy's own FDR budget"):
        verdict(study(), budget=ELondBudget(alpha=D("0.05")))
    wrong: Any = D("0.10")
    with pytest.raises(ValueError, match="policy's own FDR budget"):
        verdict(study(), budget=wrong)
    with pytest.raises(ValueError, match="no testable level left"):
        verdict(study(), budget=ELondBudget(alpha=D("0.10"), tests=10**7))


# --- round 6: one e-LOND threshold source (review r2c [3]) --------------------------------------


def threshold_mismatches(j: int) -> list[str]:
    """The S1 verdicts at e-LOND test j against the budget's own advance.

    The healthy study (log E about 9.99) is a discovery at every j <= 5 (ln 300 = 5.70); the
    small edge (d = +0.05R: each of 120 updates adds at most 0.75 x 0.05/6, so log E <= 0.75)
    is a discovery at none. Each verdict's log_threshold must be the oracle's
    ln(next_threshold) and its ``discovered`` the result ELondBudget.advance gives."""
    budget = ELondBudget(alpha=D("0.10"), tests=j - 1)
    expected = oracle_log(oracle_threshold(j))
    found: list[str] = []
    for name, episodes, discovered in (
        ("healthy", study(), True),
        ("small-edge", study(d=lambda _: D("0.05")), False),
    ):
        got = verdict(episodes, budget=budget)
        _, advanced = budget.advance(log_e_value=got.log_e)
        if got.log_threshold != expected:
            found.append(f"{name}: log_threshold")
        if (got.discovered, advanced) != (discovered, discovered):
            found.append(f"{name}: discovered")
    return found


@pytest.mark.parametrize("j", range(1, 6))
def test_s1_discovery_is_the_test_the_e_lond_advance_applies(j: int) -> None:
    budget = ELondBudget(alpha=D("0.10"), tests=j - 1)
    assert budget.next_threshold == decimal_of(oracle_threshold(j))
    assert budget.next_level == decimal_of(oracle_floored_level(j))
    assert gate_module.elond_log_threshold(budget) == oracle_log(oracle_threshold(j))
    assert threshold_mismatches(j) == []


def floored_level_log_threshold(budget: ELondBudget) -> Decimal:
    """Mutant (the round-5 producer): ln(1/alpha_j) of the floored level alpha_j."""
    with localcontext(ORACLE_CTX):
        return (1 / budget.next_level).ln().quantize(QUANTUM)


def test_restoring_the_floored_level_threshold_turns_the_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """At j = 2 the floored alpha_2 = 0.016666666666 gives 1/alpha_2 = 60.0000000024 while the
    threshold is exactly 60: the two quantized logs lie 40 quanta apart. At j = 1 (0.05 and 20,
    both exact) they agree, so the mutant is RED only where the source differs."""
    assert oracle_floored_level(2) == F(16666666666, 10**12)
    assert oracle_threshold(2) == 60
    assert (oracle_log(F(60)), oracle_log(1 / oracle_floored_level(2))) == (
        LN_60,
        LN_INVERSE_FLOORED_LEVEL_2,
    )
    assert oracle_log(F(20)) == oracle_log(1 / oracle_floored_level(1))
    assert threshold_mismatches(2) == []
    monkeypatch.setattr(gate_module, "elond_log_threshold", floored_level_log_threshold)
    assert threshold_mismatches(1) == []
    assert threshold_mismatches(2) == ["healthy: log_threshold", "small-edge: log_threshold"]
    assert verdict(study(), budget=ELondBudget(alpha=D("0.10"), tests=1)).log_threshold == (
        LN_INVERSE_FLOORED_LEVEL_2
    )


def test_the_caller_policy_decides_the_clip_and_the_lambda_cap() -> None:
    episodes = study(d=lambda i: PERIOD_D[i // 30] * 4)  # +6R, +4R, -2R, +4R before clipping
    clipped = verdict(episodes)
    xs = [(oracle_d(item) + 3) / 6 for item in canonical(episodes)]
    assert {oracle_d(item) for item in episodes} == {F(3), F(-2)}
    assert abs(clipped.log_e - oracle_log_e(xs, F(1, 20), D("0.75"))) <= TOLERANCE
    wide = verdict(episodes, gate=policy(clip_r=D(6)))
    wide_xs = [(oracle_d(item, 6) + 6) / 12 for item in canonical(episodes)]
    assert abs(wide.log_e - oracle_log_e(wide_xs, F(1, 20), D("0.75"))) <= TOLERANCE
    assert wide.log_e != clipped.log_e
    capped = verdict(study(), gate=policy(lambda_cap=D("0.5")))
    plain_xs = [(oracle_d(item) + 3) / 6 for item in canonical(study())]
    assert abs(capped.log_e - oracle_log_e(plain_xs, F(1, 20), D("0.5"))) <= TOLERANCE
    assert capped.log_e < verdict(study()).log_e


def test_a_verdict_cannot_claim_a_pass_beside_a_refusal() -> None:
    passed = verdict(study())
    refused = verdict(study(regime=lambda _: UP))
    for tampered in (
        passed.model_copy(update={"passed": False}),
        refused.model_copy(update={"passed": True}),
        refused.model_copy(update={"refusals": ()}),
        passed.model_copy(update={"discovered": False}),
        passed.model_copy(update={"refusals": (GateRefusal.ROBUSTNESS_FAILED,), "passed": False}),
        refused.model_copy(
            update={"refusals": (GateRefusal.REGIMES_BELOW_FLOOR, GateRefusal.NO_DISCOVERY)}
        ),
        passed.model_copy(update={"window_end_ns": 0, "window_start_ns": 1}),
        passed.model_copy(update={"excluded_counts": (("B", 1), ("A", 1))}),
    ):
        with pytest.raises(ValidationError):
            StudyVerdict.model_validate(tampered)
    assert StudyVerdict.model_validate(passed) == passed
    assert StudyVerdict.model_validate(refused) == refused


def test_an_episode_is_strict_native_data() -> None:
    good = slot(0, symbol="BTCUSDT", day=0, d=D(1))
    for name, value in (
        ("r_variant", 1.0),
        ("r_variant", "1"),
        ("at_ns", -1),
        ("symbol", "btc usdt"),
        ("regime_bucket", "SIDEWAYS"),
        ("exclusion", "PUMP"),
        ("episode_ref", ""),
    ):
        with pytest.raises(ValidationError):
            PairedEpisode.model_validate(good.model_dump() | {name: value})
    assert PairedEpisode.model_validate(good.model_dump()) == good


# --- round 2: the S2 policy fields -------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("s2_min_trades", 0),
        ("s2_min_n_eff", 0),
        ("s2_min_days", 0),
        ("s2_cs_alpha", D(0)),
        ("s2_cs_alpha", D("0.5")),
        ("s2_cs_lower_floor", 0.0),
        ("s2_slippage_multiple", D(0)),
        ("s2_frequency_band", D(0)),
        ("s2_frequency_band", D(1)),
    ],
)
def test_s2_policy_refuses_a_threshold_outside_its_domain(name: str, value: object) -> None:
    assert policy().s2_cs_alpha == D("0.05")
    with pytest.raises(ValidationError):
        policy(**{name: value})


# --- round 2: the change-point exception of the long/recent check -------------------------------


def change(score: str, h: str = "5") -> ChangePoint:
    return ChangePoint(significant=D(score) > D(h), score=D(score), h=D(h))


def test_a_change_point_flag_must_equal_its_own_evidence() -> None:
    assert change("5.000000000001").significant is True
    assert change("5").significant is False  # the CusumState alarm is strict: score > h
    for significant, score in ((True, "5"), (True, "1"), (False, "6")):
        with pytest.raises(ValidationError, match="its own evidence"):
            ChangePoint(significant=significant, score=D(score), h=D(5))
    with pytest.raises(ValidationError):
        ChangePoint(significant=True, score=D(6), h=D(0))
    with pytest.raises(ValidationError):
        ChangePoint(significant=1, score=D(6), h=D(5))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("long_mean", "recent_mean", "point", "passes"),
    [
        # A strict disagreement whose recent window gains passes only with a significant point.
        (D("-0.5"), D("0.1"), None, False),
        (D("-0.5"), D("0.1"), change("6"), True),
        (D("-0.5"), D("0.1"), change("5"), False),
        (D("-0.5"), D("0.1"), change("0"), False),
        # A losing recent window never carries a LOOSEN, change point or not.
        (D("0.5"), D("-0.1"), change("6"), False),
        # A zero mean has no sign: no disagreement to excuse.
        (D(0), D("0.1"), change("6"), False),
        (D("-0.5"), D(0), change("6"), False),
        # Unmeasured windows fail whatever the change point says.
        (None, D("0.1"), change("6"), False),
        (D("-0.5"), None, change("6"), False),
        # Agreement keeps its round-1 result with or without a point.
        (D("0.5"), D("0.4"), change("6"), True),
        (D("0.5"), D("0.4"), change("1"), True),
    ],
)
def test_long_recent_disagreement_passes_only_with_a_significant_change_point(
    long_mean: Decimal | None,
    recent_mean: Decimal | None,
    point: ChangePoint | None,
    passes: bool,
) -> None:
    result = report(h40(), long_mean=long_mean, recent_mean=recent_mean, change_point=point)
    assert failed(result) == (() if passes else (RobustnessName.LONG_RECENT_SIGN,))
    expected = None if recent_mean is None or long_mean is None else recent_mean
    assert observed(result, RobustnessName.LONG_RECENT_SIGN) == expected


def test_the_change_point_reaches_the_s1_verdict() -> None:
    refused = verdict(study(), long_mean=D("-0.5"))
    assert refused.refusals == (GateRefusal.ROBUSTNESS_FAILED,)
    excused = verdict(study(), long_mean=D("-0.5"), change_point=change("6"))
    assert excused.refusals == ()
    assert excused.passed is True


# --- round 2: the plateau at a grid bound ------------------------------------------------------


def test_grid_point_counts_its_existing_neighbours() -> None:
    assert (grid("0.5").neighbours, grid("0").neighbours, grid("1").neighbours) == (2, 1, 1)
    assert grid("0.5", lo="0.5", hi="0.5").neighbours == 0
    with pytest.raises(ValidationError, match="off its declared grid"):
        grid("0.55")
    with pytest.raises(ValidationError, match="off its declared grid"):
        grid("1.1")


@pytest.mark.parametrize("value", ["0", "1"])
@pytest.mark.parametrize(
    ("centres", "passes"),
    [
        ((D("0.1"),), True),
        ((D(0),), True),
        ((D("-0.000000000001"),), False),
        ((None,), False),
        ((D("0.1"), D("0.2")), False),
        ((), False),
        (None, False),
    ],
)
def test_plateau_at_a_grid_bound_accepts_exactly_the_one_existing_neighbour(
    value: str, centres: Sequence[Decimal | None] | None, passes: bool
) -> None:
    result = report(h40(), centres=centres, grid_point=grid(value))
    assert failed(result) == (() if passes else (RobustnessName.PLATEAU,))
    if passes:
        assert centres is not None
        assert observed(result, RobustnessName.PLATEAU) == centres[0]


def test_plateau_of_a_one_point_grid_is_unmeasured() -> None:
    point = grid("0.5", lo="0.5", hi="0.5")
    for centres in ((), (D("0.1"),), (D("0.1"), D("0.2"))):
        result = report(h40(), centres=centres, grid_point=point)
        assert failed(result) == (RobustnessName.PLATEAU,)
        assert observed(result, RobustnessName.PLATEAU) is None


def test_an_interior_point_still_needs_both_neighbours() -> None:
    assert failed(report(h40(), centres=(D("0.1"),))) == (RobustnessName.PLATEAU,)
    assert failed(report(h40(), centres=(D("0.1"),), grid_point=grid("0"))) == ()


# --- round 2: the doubled floor of an ESTIMATE-carried LOOSEN ----------------------------------


@pytest.mark.parametrize(
    ("share", "floor", "passes"),
    [
        (D(0), 100, True),
        (D("0.5"), 100, True),  # half is not "mainly"
        (D("0.500000000001"), 200, False),
        (D(1), 200, False),
        (None, 200, False),  # unknown attribution is read as ESTIMATE-carried
    ],
)
def test_an_estimate_carried_loosen_doubles_the_effective_sample_floor(
    share: Decimal | None, floor: int, passes: bool
) -> None:
    got = verdict(study(), estimate_share=share)
    assert got.n_eff == D(STUDY_SIZE)
    assert (got.min_obs, got.estimate_share) == (floor, share)
    assert got.refusals == (() if passes else (GateRefusal.N_EFF_BELOW_FLOOR,))


def test_the_doubled_floor_boundary_is_twice_the_caller_floor() -> None:
    at_floor = verdict(study(), gate=policy(s1_min_obs=60), estimate_share=D(1))
    above = verdict(study(), gate=policy(s1_min_obs=61), estimate_share=D(1))
    assert (at_floor.min_obs, at_floor.refusals) == (120, ())
    assert (above.min_obs, above.refusals) == (122, (GateRefusal.N_EFF_BELOW_FLOOR,))


@pytest.mark.parametrize("share", [D("-0.1"), D("1.1"), 0.5])
def test_an_estimate_share_outside_the_unit_interval_is_refused(share: object) -> None:
    with pytest.raises(ValidationError, match="estimate_share"):
        verdict(study(), estimate_share=share)


def test_the_evidence_is_strict_and_complete() -> None:
    values: dict[str, Any] = {
        "grid_point": INTERIOR,
        "neighbour_centres": CENTRES,
        "long_mean": LONG_MEAN,
        "recent_mean": RECENT_MEAN,
        "change_point": None,
        "estimate_share": NO_ESTIMATE,
    }
    assert LoosenEvidence(**values).neighbour_centres == CENTRES
    for missing in sorted(values):
        with pytest.raises(ValidationError, match=missing):
            LoosenEvidence(**{k: v for k, v in values.items() if k != missing})
    with pytest.raises(ValidationError):
        LoosenEvidence(**(values | {"long_mean": 0.5}))


# --- round 2: evaluate_paper_stage (S2) --------------------------------------------------------

PAPER_SIZE: Final = 60
PAPER_D: Final = (D("1.0"), D("0.5"))
GOOD_SLIP: Final = SlippageEvidence(paper=D("1.2"), model=D(1))
PREDICTED: Final = D(30)


@cache
def s1_passed() -> StudyVerdict:
    got = verdict(study())
    assert got.passed is True
    assert got.window_end_ns == 4 * DAY_NS + 119
    return got


def paper(
    count: int = PAPER_SIZE,
    *,
    days: Sequence[int] = (10, 11),
    offset: int = 0,
    d: Callable[[int], Decimal] = lambda i: PAPER_D[i % 2],
    excluded: int = 0,
) -> list[PairedEpisode]:
    slots = [
        slot(i, symbol=SYMBOLS[i % 6], day=0, d=d(i)).model_copy(
            # Pairs of slots share a day, so every day sees both alternating differences.
            update={"at_ns": days[(i // 2) % len(days)] * DAY_NS + offset + i}
        )
        for i in range(count)
    ]
    return slots + [
        slot(
            5000 + i,
            symbol="BTCUSDT",
            day=0,
            d=D(-100),
            exclusion=tuple(ExclusionReason)[i % len(ExclusionReason)],
        ).model_copy(update={"at_ns": days[0] * DAY_NS + offset + 5000 + i})
        for i in range(excluded)
    ]


def paper_verdict(  # noqa: PLR0913 - every evaluate_paper_stage input stays an explicit keyword
    episodes: Sequence[PairedEpisode],
    *,
    gate: GatePolicy | None = None,
    s1: StudyVerdict | None = None,
    overlap_lags: int | None = 0,
    slippage: SlippageEvidence | None = GOOD_SLIP,
    predicted: Decimal | None = PREDICTED,
    incidents: int | None = 0,
    prereg_hash: str = PREREG_HASH,
    variant_ref: str = VARIANT,
) -> PaperVerdict:
    return evaluate_paper_stage(
        episodes,
        policy=gate or policy(),
        s1=s1 or s1_passed(),
        overlap_lags=overlap_lags,
        slippage=slippage,
        predicted_trades_per_day=predicted,
        protection_incidents=incidents,
        prereg_hash=prereg_hash,
        variant_ref=variant_ref,
    )


def oracle_cs(xs: Sequence[Fraction], alpha: Fraction, cap: Decimal) -> tuple[Decimal, Decimal]:
    """PrPl-EB running-intersection CS of PLAN 5.5 at two-sided level alpha, in x units."""
    with localcontext(ORACLE_CTX):
        level = (D(2) * D(alpha.denominator) / D(alpha.numerator)).ln()
        total = residual = penalty = weights = weighted = D(0)
        lower, upper = D(0), D(1)
        for t, fraction in enumerate(xs, 1):
            x = D(fraction.numerator) / D(fraction.denominator)
            mean_before = (D("0.5") + total) / t
            variance_before = (D("0.25") + residual) / t
            lam = min(cap, (2 * level / (variance_before * t * D(t + 1).ln())).sqrt())
            penalty += 4 * (x - mean_before) ** 2 * (-(1 - lam).ln() - lam) / 4
            weights += lam
            weighted += lam * x
            total += x
            residual += (x - (D("0.5") + total) / (t + 1)) ** 2
            width = (level + penalty) / weights
            lower = max(lower, weighted / weights - width)
            upper = min(upper, weighted / weights + width)
        return lower, upper


def oracle_paper_cs(episodes: Sequence[PairedEpisode]) -> tuple[Decimal, Decimal]:
    xs = [(oracle_d(item) + 3) / 6 for item in canonical(episodes)]
    lower, upper = oracle_cs(xs, F(1, 10), D("0.75"))  # one-sided 5% per side
    with localcontext(ORACLE_CTX):
        return lower * 6 - 3, upper * 6 - 3


def test_healthy_paper_window_passes_s2_with_its_measured_numbers() -> None:
    episodes = paper()
    got = paper_verdict(episodes)
    lower, upper = oracle_paper_cs(episodes)
    assert got.passed is True
    assert got.refusals == ()
    assert (got.stage, got.n, got.n_eff, got.days) == ("S2", PAPER_SIZE, D(PAPER_SIZE), 2)
    assert got.mean_d == D("0.75")
    assert got.cs_alpha == D("0.05")
    assert abs(got.cs_lower - lower) <= TOLERANCE
    assert abs(got.cs_upper - upper) <= TOLERANCE
    assert D("-0.05") <= got.cs_lower <= D("0.75") <= got.cs_upper
    assert (got.slippage_ratio, got.trades_per_day, got.frequency_ratio) == (
        D("1.2"),
        D(30),
        D(1),
    )
    assert got.protection_incidents == 0
    assert got.excluded_counts == ()
    assert got.s1_window_end_ns == 4 * DAY_NS + 119
    assert (got.window_start_ns, got.window_end_ns) == (10 * DAY_NS, 11 * DAY_NS + 59)
    assert got.policy_hash == "ab" * 32
    assert (got.prereg_hash, got.variant_ref) == (PREREG_HASH, VARIANT)
    assert PaperVerdict.from_bytes(got.canonical_bytes()) == got


def test_s2_cs_is_the_one_sided_level_not_the_two_sided_one() -> None:
    # One-sided 95% is the two-sided 90% sequence: narrower than a two-sided 95% one.
    episodes = paper()
    got = paper_verdict(episodes)
    xs = [(oracle_d(item) + 3) / 6 for item in canonical(episodes)]
    wide_lower, _ = oracle_cs(xs, F(1, 20), D("0.75"))
    with localcontext(ORACLE_CTX):
        assert got.cs_lower > wide_lower * 6 - 3 + D("0.01")
    tighter = paper_verdict(episodes, gate=policy(s2_cs_alpha=D("0.025")))
    assert abs(tighter.cs_lower - (wide_lower * 6 - 3)) <= TOLERANCE


def test_s2_never_passes_without_a_passed_s1() -> None:
    refused_s1 = verdict(study(regime=lambda _: UP))
    got = paper_verdict(paper(), s1=refused_s1)
    assert got.refusals == (PaperRefusal.S1_NOT_PASSED,)
    assert got.passed is False


def test_s2_takes_only_trades_after_the_s1_window() -> None:
    # S1 ends at day 4 + 119 ns: a paper window starting there is not fresh, one ns later is.
    stale = paper_verdict(paper(days=(4, 5), offset=119))
    fresh = paper_verdict(paper(days=(4, 5), offset=120))
    assert stale.refusals == (PaperRefusal.DATA_NOT_FRESH,)
    assert stale.window_start_ns == 4 * DAY_NS + 119
    assert fresh.refusals == ()


def test_s2_refuses_an_s1_verdict_of_another_policy() -> None:
    with pytest.raises(ValueError, match="another policy"):
        paper_verdict(paper(), gate=policy(policy_hash="cd" * 32))


S1_OF_ANOTHER_REGISTRATION: Final = "the S1 verdict belongs to another pre-registration"
S1_OF_ANOTHER_VARIANT: Final = "the S1 verdict measured another variant"


@pytest.mark.parametrize(
    ("guard", "identity", "message"),
    [
        ("_s1_same_registration", {"prereg_hash": "ce" * 32}, S1_OF_ANOTHER_REGISTRATION),
        ("_s1_same_variant", {"variant_ref": OTHER_VARIANT}, S1_OF_ANOTHER_VARIANT),
    ],
    ids=["registration", "variant"],
)
def test_s2_refuses_the_s1_verdict_of_another_registration_or_variant(
    monkeypatch: pytest.MonkeyPatch, guard: str, identity: dict[str, Any], message: str
) -> None:
    """Review r2a [0]: a passed S1 of variant A never carries the paper trades of variant B.
    The S1 verdict is the real producer's, passed under the same policy and window; only one
    identity field differs from the paper study's."""
    foreign = verdict(study(), **identity)
    assert (foreign.passed, foreign.policy_hash) == (True, s1_passed().policy_hash)
    assert foreign.window_end_ns == s1_passed().window_end_ns
    with pytest.raises(ValueError, match=message):
        paper_verdict(paper(), s1=foreign)
    # Lesson 81: without exactly this binding the same call yields a passed S2 verdict.
    monkeypatch.setattr(gate_module, guard, lambda *_: None)
    got = paper_verdict(paper(), s1=foreign)
    assert (got.passed, got.refusals) == (True, ())
    assert (got.prereg_hash, got.variant_ref) == (PREREG_HASH, VARIANT)


@pytest.mark.parametrize("producer", [evaluate_study, evaluate_paper_stage])
def test_the_verdict_identity_is_a_required_keyword_without_default(
    producer: Callable[..., object],
) -> None:
    parameters = inspect.signature(producer).parameters
    for name in ("prereg_hash", "variant_ref"):
        assert parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        assert parameters[name].default is inspect.Parameter.empty
    with pytest.raises(TypeError, match="prereg_hash"):
        producer(study(), policy=policy())


def test_paired_paper_trades_below_the_floor_fail_alone() -> None:
    at_floor = paper_verdict(paper(50), predicted=D(25))
    below = paper_verdict(paper(49), predicted=D(25))
    assert (at_floor.n, at_floor.refusals) == (50, ())
    assert (below.n, below.refusals) == (49, (PaperRefusal.TRADES_BELOW_FLOOR,))


def test_effective_paper_sample_below_the_floor_fails_alone() -> None:
    assert paper_verdict(paper(), gate=policy(s2_min_n_eff=60)).refusals == ()
    below = paper_verdict(paper(), gate=policy(s2_min_n_eff=61))
    assert below.refusals == (PaperRefusal.N_EFF_BELOW_FLOOR,)
    unknown = paper_verdict(paper(), overlap_lags=None)
    assert (unknown.n_eff, unknown.refusals) == (None, (PaperRefusal.N_EFF_BELOW_FLOOR,))


def test_one_paper_day_fails_the_day_floor_alone() -> None:
    got = paper_verdict(paper(days=(10,)), predicted=D(60))
    assert (got.days, got.trades_per_day) == (1, D(60))
    assert got.refusals == (PaperRefusal.DAYS_BELOW_FLOOR,)


def test_cs_lower_bound_below_the_floor_fails_alone() -> None:
    # Mean +0.05R with a +2R/-1.9R swing: the mean is positive, the lower bound is far below.
    noisy = paper(d=lambda i: (D(2), D("-1.9"))[i % 2])
    got = paper_verdict(noisy)
    assert got.mean_d == D("0.05")
    assert got.cs_lower < D("-0.05")
    assert abs(got.cs_lower - oracle_paper_cs(noisy)[0]) <= TOLERANCE
    assert got.refusals == (PaperRefusal.CS_LOWER_BELOW_FLOOR,)
    # The boundary is the caller's floor itself.
    healthy = paper_verdict(paper())
    assert paper_verdict(paper(), gate=policy(s2_cs_lower_floor=healthy.cs_lower)).passed
    raised = policy(s2_cs_lower_floor=healthy.cs_lower + D("1e-12"))
    assert paper_verdict(paper(), gate=raised).refusals == (PaperRefusal.CS_LOWER_BELOW_FLOOR,)


def test_a_mean_difference_of_zero_fails_alone() -> None:
    low_floor = policy(s2_cs_lower_floor=D(-3))
    flat = paper_verdict(paper(d=lambda i: (D(1), D(-1))[i % 2]), gate=low_floor)
    assert flat.mean_d == D(0)
    assert flat.refusals == (PaperRefusal.MEAN_NOT_POSITIVE,)
    tilted = paper(d=lambda i: (D("1.000000000001"), D(-1))[i % 2])
    assert paper_verdict(tilted, gate=low_floor).refusals == ()


@pytest.mark.parametrize(
    ("slippage", "passes"),
    [
        (SlippageEvidence(paper=D("1.5"), model=D(1)), True),
        (SlippageEvidence(paper=D(0), model=D(1)), True),
        (SlippageEvidence(paper=D("1.500000000001"), model=D(1)), False),
        (SlippageEvidence(paper=D(3), model=D(2)), True),
        (SlippageEvidence(paper=D(4), model=D(2)), False),
        (None, False),
    ],
)
def test_paper_slippage_above_the_model_multiple_fails_alone(
    slippage: SlippageEvidence | None, passes: bool
) -> None:
    got = paper_verdict(paper(), slippage=slippage)
    assert got.refusals == (() if passes else (PaperRefusal.SLIPPAGE_ABOVE_MODEL,))
    assert (got.slippage_ratio is None) is (slippage is None)


def test_slippage_evidence_is_strict() -> None:
    for paper_value, model in ((D(-1), D(1)), (D(1), D(0)), (1.0, D(1))):
        with pytest.raises(ValidationError):
            SlippageEvidence(paper=paper_value, model=model)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("predicted", "passes"),
    [
        (D(30), True),
        (D(20), True),  # observed 30 is +50%
        (D(60), True),  # observed 30 is -50%
        (D("19.99"), False),
        (D("60.01"), False),
        (None, False),
    ],
)
def test_trade_frequency_outside_half_of_the_s1_prediction_fails_alone(
    predicted: Decimal | None, passes: bool
) -> None:
    got = paper_verdict(paper(), predicted=predicted)
    assert got.trades_per_day == D(30)
    assert got.refusals == (() if passes else (PaperRefusal.FREQUENCY_OUTSIDE_BAND,))


def test_trade_frequency_counts_every_trade_over_the_spanned_utc_days() -> None:
    # Days 10 and 12 span three UTC days, so 60 trades are 20 a day.
    got = paper_verdict(paper(days=(10, 12)), predicted=D(20))
    assert (got.days, got.trades_per_day, got.refusals) == (2, D(20), ())
    with pytest.raises(ValueError, match="predicted trade frequency"):
        paper_verdict(paper(), predicted=D(0))


@pytest.mark.parametrize(("incidents", "passes"), [(0, True), (1, False), (None, False)])
def test_a_protection_incident_fails_alone(incidents: int | None, passes: bool) -> None:
    got = paper_verdict(paper(), incidents=incidents)
    assert got.protection_incidents == incidents
    assert got.refusals == (() if passes else (PaperRefusal.PROTECTION_INCIDENT,))


@pytest.mark.parametrize("incidents", [True, -1, D(0)])
def test_protection_incidents_are_a_native_count(incidents: Any) -> None:
    with pytest.raises(ValueError, match="native nonnegative count"):
        paper_verdict(paper(), incidents=incidents)


def test_paper_exclusions_above_the_cap_fail_alone_and_never_feed_the_evidence() -> None:
    within = paper_verdict(paper(excluded=25), predicted=D("42.5"))  # 25/85 = 29.4%
    above = paper_verdict(paper(excluded=26), predicted=D(43))  # 26/86 = 30.2%
    assert within.refusals == ()
    assert above.refusals == (PaperRefusal.EXCLUDED_SHARE_ABOVE_CAP,)
    healthy = paper_verdict(paper())
    assert (above.n, above.cs_lower, above.mean_d) == (
        healthy.n,
        healthy.cs_lower,
        healthy.mean_d,
    )
    assert sum(count for _, count in above.excluded_counts) == 26


def test_a_fully_excluded_paper_window_passes_nothing() -> None:
    got = paper_verdict(paper(0, excluded=6), predicted=D(6))
    assert got.passed is False
    assert (got.n, got.n_eff, got.mean_d, got.days) == (0, None, None, 0)
    assert got.refusals == (
        PaperRefusal.TRADES_BELOW_FLOOR,
        PaperRefusal.N_EFF_BELOW_FLOOR,
        PaperRefusal.DAYS_BELOW_FLOOR,
        PaperRefusal.CS_LOWER_BELOW_FLOOR,
        PaperRefusal.MEAN_NOT_POSITIVE,
        PaperRefusal.EXCLUDED_SHARE_ABOVE_CAP,
    )


def test_every_missing_s2_input_refuses_in_catalogue_order() -> None:
    got = paper_verdict(paper(), overlap_lags=None, slippage=None, predicted=None, incidents=None)
    assert got.refusals == (
        PaperRefusal.N_EFF_BELOW_FLOOR,
        PaperRefusal.SLIPPAGE_ABOVE_MODEL,
        PaperRefusal.FREQUENCY_OUTSIDE_BAND,
        PaperRefusal.PROTECTION_INCIDENT,
    )
    assert (got.slippage_ratio, got.frequency_ratio, got.protection_incidents) == (
        None,
        None,
        None,
    )


def test_s2_input_order_never_changes_the_verdict() -> None:
    episodes = paper()
    assert paper_verdict(episodes[::-1]) == paper_verdict(episodes)


PASSES_WITHOUT_REFUSAL: Final = "a verdict passes exactly when it carries no refusal"
WINDOW_ORDERED: Final = "evidence window is ordered"
# The healthy paper window is [10 d, 11 d + 59 ns] after an S1 window ending at 4 d + 119 ns.
# Ending it one ns before day 10 reverses it while it still starts after S1, so the window
# order check alone refuses it: _paper_fresh has nothing to refuse (lesson 46).
REVERSED_FRESH_WINDOW: Final[dict[str, Any]] = {"window_end_ns": 10 * DAY_NS - 1}


def test_a_paper_verdict_cannot_claim_a_pass_beside_a_refusal() -> None:
    passed = paper_verdict(paper())
    refused = paper_verdict(paper(), incidents=1)
    for tampered, message in (
        (passed.model_copy(update={"passed": False}), PASSES_WITHOUT_REFUSAL),
        (refused.model_copy(update={"passed": True}), PASSES_WITHOUT_REFUSAL),
        # Also refused by _paper_protection (one incident, no refusal); the pass check runs first.
        (refused.model_copy(update={"refusals": ()}), PASSES_WITHOUT_REFUSAL),
        (
            refused.model_copy(
                update={
                    "refusals": (PaperRefusal.PROTECTION_INCIDENT, PaperRefusal.S1_NOT_PASSED),
                }
            ),
            "refusal reasons are distinct in catalogue order",
        ),
        (passed.model_copy(update=REVERSED_FRESH_WINDOW), WINDOW_ORDERED),
        (
            passed.model_copy(update={"excluded_counts": (("B", 1), ("A", 1))}),
            "excluded counts use distinct sorted reasons",
        ),
        (passed.model_copy(update={"stage": "S1"}), "Input should be 'S2'"),
    ):
        with pytest.raises(ValidationError, match=message):
            PaperVerdict.model_validate(tampered)
    assert PaperVerdict.model_validate(passed) == passed
    assert PaperVerdict.model_validate(refused) == refused


# --- round 5: the seven policy-free guards of a PaperVerdict -------------------------------------

PAPER_GUARDS: Final = (
    "_paper_window_ordered",
    "_paper_fresh",
    "_paper_protection",
    "_paper_n_eff_measured",
    "_paper_slippage_measured",
    "_paper_frequency_measured",
    "_paper_mean_sign",
)
"""The seven named policy-free guards of PaperVerdict: the window order, freshness, protection
incidents, the unmeasured n_eff, slippage and frequency ratios and the sign of mean_d; a mutant
deletes exactly one of them. The count implications of n, days and n_eff (every s2_min_* is at
least 1) and the n/days/mean_d cross-field check are not guarded yet: next-round work. The
tuple is compared with the calls the AST of PaperVerdict._consistent makes."""
FRESH_REFUSAL: Final = (
    "DATA_NOT_FRESH is carried exactly when the paper window starts at or before the S1 window end"
)
PROTECTION_REFUSAL: Final = (
    "PROTECTION_INCIDENT is carried exactly when the incidents are unmeasured or positive"
)
N_EFF_UNMEASURED: Final = "an unmeasured n_eff carries N_EFF_BELOW_FLOOR"
SLIPPAGE_UNMEASURED: Final = "an unmeasured slippage ratio carries SLIPPAGE_ABOVE_MODEL"
FREQUENCY_UNMEASURED: Final = "an unmeasured frequency ratio carries FREQUENCY_OUTSIDE_BAND"
MEAN_NOT_ABOVE_ZERO: Final = "an unmeasured or negative mean_d carries MEAN_NOT_POSITIVE"
MEAN_ABOVE_ZERO: Final = "a positive mean_d never carries MEAN_NOT_POSITIVE"


def low_floor() -> GatePolicy:
    """A CS floor no window misses (-clip_r), so the mean alone decides, as in the goldens above."""
    return policy(s2_cs_lower_floor=D(-3))


PAPER_GOLDENS: Final[dict[str, Callable[[], PaperVerdict]]] = {
    # Representative evaluate_paper_stage goldens of the round-2 tests above, with their exact
    # inputs (each other producer call above builds, and so validates, its own PaperVerdict).
    "healthy": lambda: paper_verdict(paper()),
    "stale": lambda: paper_verdict(paper(days=(4, 5), offset=119)),
    "fresh": lambda: paper_verdict(paper(days=(4, 5), offset=120)),
    "s1-not-passed": lambda: paper_verdict(paper(), s1=verdict(study(regime=lambda _: UP))),
    "cs-tighter-level": lambda: paper_verdict(paper(), gate=policy(s2_cs_alpha=D("0.025"))),
    "trades-at-floor": lambda: paper_verdict(paper(50), predicted=D(25)),
    "trades-below-floor": lambda: paper_verdict(paper(49), predicted=D(25)),
    "n-eff-at-floor": lambda: paper_verdict(paper(), gate=policy(s2_min_n_eff=60)),
    "n-eff-below-floor": lambda: paper_verdict(paper(), gate=policy(s2_min_n_eff=61)),
    "n-eff-unknown": lambda: paper_verdict(paper(), overlap_lags=None),
    "one-day": lambda: paper_verdict(paper(days=(10,)), predicted=D(60)),
    "cs-lower-noisy": lambda: paper_verdict(paper(d=lambda i: (D(2), D("-1.9"))[i % 2])),
    "mean-zero": lambda: paper_verdict(paper(d=lambda i: (D(1), D(-1))[i % 2]), gate=low_floor()),
    "mean-tilted": lambda: paper_verdict(
        paper(d=lambda i: (D("1.000000000001"), D(-1))[i % 2]), gate=low_floor()
    ),
    # New edge: a mean of -5e-13 R is displayed as -0E-12 and still refuses.
    "mean-negative-zero": lambda: paper_verdict(
        paper(d=lambda i: (D(1), D("-1.000000000001"))[i % 2]), gate=low_floor()
    ),
    "slippage-above": lambda: paper_verdict(
        paper(), slippage=SlippageEvidence(paper=D("1.500000000001"), model=D(1))
    ),
    "slippage-unmeasured": lambda: paper_verdict(paper(), slippage=None),
    "frequency-outside": lambda: paper_verdict(paper(), predicted=D("19.99")),
    "frequency-unmeasured": lambda: paper_verdict(paper(), predicted=None),
    "frequency-spanned-days": lambda: paper_verdict(paper(days=(10, 12)), predicted=D(20)),
    "incident": lambda: paper_verdict(paper(), incidents=1),
    "incident-unmeasured": lambda: paper_verdict(paper(), incidents=None),
    "excluded-within": lambda: paper_verdict(paper(excluded=25), predicted=D("42.5")),
    "excluded-above": lambda: paper_verdict(paper(excluded=26), predicted=D(43)),
    "fully-excluded": lambda: paper_verdict(paper(0, excluded=6), predicted=D(6)),
    "every-input-missing": lambda: paper_verdict(
        paper(), overlap_lags=None, slippage=None, predicted=None, incidents=None
    ),
}
PAPER_TAMPERS: Final[list[tuple[str, str, dict[str, Any], str]]] = [
    # (guard, golden it tampers, the one changed field, the guard's own message)
    ("_paper_window_ordered", "healthy", REVERSED_FRESH_WINDOW, WINDOW_ORDERED),
    ("_paper_fresh", "healthy", {"window_start_ns": 4 * DAY_NS + 119}, FRESH_REFUSAL),
    ("_paper_fresh", "stale", {"window_start_ns": 4 * DAY_NS + 120}, FRESH_REFUSAL),
    ("_paper_protection", "healthy", {"protection_incidents": 1}, PROTECTION_REFUSAL),
    ("_paper_protection", "healthy", {"protection_incidents": None}, PROTECTION_REFUSAL),
    ("_paper_protection", "incident", {"protection_incidents": 0}, PROTECTION_REFUSAL),
    ("_paper_n_eff_measured", "healthy", {"n_eff": None}, N_EFF_UNMEASURED),
    ("_paper_slippage_measured", "healthy", {"slippage_ratio": None}, SLIPPAGE_UNMEASURED),
    ("_paper_frequency_measured", "healthy", {"frequency_ratio": None}, FREQUENCY_UNMEASURED),
    ("_paper_mean_sign", "healthy", {"mean_d": D("-0.75")}, MEAN_NOT_ABOVE_ZERO),
    ("_paper_mean_sign", "healthy", {"mean_d": None}, MEAN_NOT_ABOVE_ZERO),
    ("_paper_mean_sign", "mean-zero", {"mean_d": D("0.5")}, MEAN_ABOVE_ZERO),
]
TAMPER_IDS: Final = [
    f"{guard}-{golden}-{'-'.join(f'{key}={value}' for key, value in update.items())}"
    for guard, golden, update, _ in PAPER_TAMPERS
]


def test_every_policy_free_guard_has_its_tampering_row() -> None:
    assert sorted({row[0] for row in PAPER_TAMPERS}) == sorted(PAPER_GUARDS)
    assert all(callable(getattr(gate_module, name)) for name in PAPER_GUARDS)


def paper_guard_calls(source: str) -> tuple[str, ...]:
    """The ``_paper_*`` functions PaperVerdict._consistent calls, in source order (from the AST,
    not from a hand-kept list)."""
    tree = ast.parse(source)
    verdict_class = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PaperVerdict"
    )
    consistent = next(
        node
        for node in verdict_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "_consistent"
    )
    found: list[tuple[int, int, str]] = [
        (node.lineno, node.col_offset, node.func.id)
        for node in ast.walk(consistent)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.startswith("_paper_")
    ]
    return tuple(name for _, _, name in sorted(found))


GUARD_ANCHOR: Final = "        _paper_mean_sign(self)\n"


def test_paper_guards_are_the_guard_calls_of_the_validator() -> None:
    """Review r5a [1]: PAPER_GUARDS is the list PaperVerdict._consistent actually calls, so a
    guard added there without its tampering row is found."""
    source = inspect.getsource(gate_module)
    assert paper_guard_calls(source) == PAPER_GUARDS
    # Lesson 81: a guard planted into the real validator source is found by the same reading.
    assert source.count(GUARD_ANCHOR) == 1
    planted = source.replace(GUARD_ANCHOR, GUARD_ANCHOR + "        _paper_counts(self)\n")
    assert paper_guard_calls(planted) == (*PAPER_GUARDS, "_paper_counts")


@pytest.mark.parametrize(("guard", "golden", "update", "message"), PAPER_TAMPERS, ids=TAMPER_IDS)
def test_a_paper_verdict_tampered_in_one_field_is_refused_by_its_own_guard(
    monkeypatch: pytest.MonkeyPatch, guard: str, golden: str, update: dict[str, Any], message: str
) -> None:
    genuine = PAPER_GOLDENS[golden]()
    assert PaperVerdict.model_validate(genuine) == genuine
    tampered = genuine.model_copy(update=update)
    with pytest.raises(ValidationError, match=message):
        PaperVerdict.model_validate(tampered)
    # Lesson 81: deleting exactly this guard lets the same tampered verdict through.
    monkeypatch.setattr(gate_module, guard, lambda *_: None)
    assert PaperVerdict.model_validate(tampered) == tampered


@pytest.mark.parametrize("name", sorted(PAPER_GOLDENS))
def test_every_paper_golden_satisfies_each_policy_free_guard(name: str) -> None:
    genuine = PAPER_GOLDENS[name]()
    assert PaperVerdict.model_validate(genuine) == genuine
    for guard in PAPER_GUARDS:
        getattr(gate_module, guard)(genuine)


def test_a_displayed_zero_mean_comes_from_a_zero_and_from_either_side_of_it() -> None:
    zero, tilted, negative = (
        PAPER_GOLDENS[name]() for name in ("mean-zero", "mean-tilted", "mean-negative-zero")
    )
    assert zero.mean_d == tilted.mean_d == negative.mean_d == 0
    assert PaperRefusal.MEAN_NOT_POSITIVE in zero.refusals
    assert PaperRefusal.MEAN_NOT_POSITIVE not in tilted.refusals
    assert PaperRefusal.MEAN_NOT_POSITIVE in negative.refusals


def zero_mean_refuses(verdict: PaperVerdict) -> None:
    """Over-strict mutant of _paper_mean_sign: a displayed zero is read as not positive."""
    mean = verdict.mean_d
    if (mean is None or mean <= 0) is not (PaperRefusal.MEAN_NOT_POSITIVE in verdict.refusals):
        raise ValueError("over-strict mean guard")


def zero_mean_passes(verdict: PaperVerdict) -> None:
    """Over-strict mutant of _paper_mean_sign: a displayed zero is read as positive."""
    mean = verdict.mean_d
    if (mean is None or mean < 0) is not (PaperRefusal.MEAN_NOT_POSITIVE in verdict.refusals):
        raise ValueError("over-strict mean guard")


@pytest.mark.parametrize(
    ("mutant", "golden"),
    [
        (zero_mean_refuses, "mean-tilted"),
        (zero_mean_passes, "mean-zero"),
        (zero_mean_passes, "mean-negative-zero"),
    ],
    ids=["zero-read-as-refusing", "zero-read-as-positive", "negative-zero-read-as-positive"],
)
def test_a_mean_guard_that_decides_a_displayed_zero_refuses_a_genuine_golden(
    monkeypatch: pytest.MonkeyPatch, mutant: Callable[[PaperVerdict], None], golden: str
) -> None:
    assert PAPER_GOLDENS[golden]().mean_d == 0
    monkeypatch.setattr(gate_module, "_paper_mean_sign", mutant)
    with pytest.raises(ValidationError, match="over-strict mean guard"):
        PAPER_GOLDENS[golden]()


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("n", -1),
        ("n", True),
        ("n", INT64_MAX + 1),
        ("days", -1),
        ("days", D(2)),
        ("protection_incidents", -1),
        ("protection_incidents", True),
        ("excluded_counts", (("DATA_QUALITY", -1),)),
    ],
)
def test_paper_verdict_counts_are_native_non_negative_int64(field: str, bad: object) -> None:
    assert INT64_MAX == 9223372036854775807
    genuine = PAPER_GOLDENS["healthy"]()
    for good in ({"n": INT64_MAX}, {"days": 0}, {"excluded_counts": (("DATA_QUALITY", 0),)}):
        checked = genuine.model_copy(update=good)
        assert PaperVerdict.model_validate(checked) == checked
    with pytest.raises(ValidationError):
        PaperVerdict.model_validate(genuine.model_copy(update={field: bad}))


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("prereg_hash", "9A" * 32),
        ("prereg_hash", "9a" * 31),
        ("prereg_hash", None),
        ("variant_ref", ""),
        ("variant_ref", "v" * 161),
        ("variant_ref", None),
    ],
)
def test_the_verdict_identity_is_strict_data(field: str, bad: object) -> None:
    """Both verdicts carry a lower-case sha256 registration and a non-empty bounded variant."""
    changes: dict[str, Any] = {field: bad}
    s1 = s1_passed()
    s2 = PAPER_GOLDENS["healthy"]()
    for genuine in (s1, s2):
        assert type(genuine).model_validate(genuine) == genuine
        with pytest.raises(ValidationError, match=field):
            type(genuine).model_validate(genuine.model_copy(update=changes))
    with pytest.raises(ValidationError, match=field):
        verdict(study(), **changes)
