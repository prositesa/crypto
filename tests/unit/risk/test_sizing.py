"""Sizing components of the risk engine (Phase 4 plan, task R6): the Kelly cap of the evidence
ladder, the brakes, the effective risk fraction, the stop sanity, the liquidation requirement, the
leverage choice (D-04) and the two no-martingale rules (RK-54, RK-55).

Case ids follow the plan: KL-01..07 the Kelly cap (KL-07 holds the LIVE counterexample: R = 50 x
0, 5 x +5, 10 x -1, then -0.001), VT-02/03 the volatility brake, LQ-03..06 the leverage choice,
KS-07 the brakes only reduce (its property form is in ``test_risk_math_properties.py``, part three).
Thresholds come from the registry defaults (``support.make_limits``, ``support.make_method``);
expected values are written out or computed with ``fractions.Fraction`` oracles, never with the
engine.
"""

import dataclasses
from collections.abc import Sequence
from decimal import Context, Decimal
from fractions import Fraction
from math import isqrt
from typing import Any, Final

import pytest

from tests.unit.risk.input_support import make_outcome
from tests.unit.risk.support import CREATED_UTC_NS, make_limits, make_method
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue, SessionGroup
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.market_models import SessionType
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    SessionSegment,
    TradeOutcome,
    synthetic_paper_table,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import LiquidationStatus, bracket_for, liquidation_price
from trader_domain.risk_sizing import (
    KELLY_QUANTILES,
    KellyPhase,
    KellyState,
    LeverageCase,
    add_on_loss_side,
    choose_leverage,
    day_multiplier,
    drawdown_multiplier,
    effective_risk_fraction,
    kelly_cap,
    kelly_fraction_for,
    kelly_lcb_fraction,
    kelly_start,
    kelly_terms,
    liquidation_requirement,
    notional_to_risk_fraction,
    reentry_clip,
    resume_multiplier,
    round_trip_cost_fraction,
    session_multiplier,
    stop_distance_fraction,
    stop_sanity,
    streak_multiplier,
    student_quantile,
    vol_multiplier,
)
from trader_domain.risk_stats import AtrEstimate, VolQuality
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, MarginModel

LIMITS: Final = make_limits()
METHOD: Final = make_method()
TERMS: Final = kelly_terms(LIMITS, METHOD)
WIDE_TERMS: Final = dataclasses.replace(
    TERMS, probe_fraction=Decimal("0.00001"), max_fraction=Decimal("0.05")
)
"""The ladder with a tiny probe and a wide per-trade cap, so a raw Kelly value lies inside the
clamp (inputs of the tests, not limits of the product)."""
Z90: Final = Fraction("1.2816")
KAPPA: Final = Fraction(LIMITS.kelly_fraction)
WEEK_NS: Final = METHOD.kelly_step_up_period_s * NS_PER_S
T0: Final = CREATED_UTC_NS
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
BTC: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH: Final = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
ATR_OK: Final = AtrEstimate(quality=VolQuality.OK, atr=Decimal(400), bars=200)
COUNTER: Final[Sequence[int | str | Decimal]] = (0,) * 50 + (5,) * 5 + (-1,) * 10
"""The LIVE counterexample of the plan (KL-07): a positive edge whose raw quarter Kelly is tiny
(about 6.2E-5) and RISES after one more loss of -0.001."""


def outcomes(results: Sequence[int | str | Decimal], **overrides: Any) -> list[TradeOutcome]:
    """Closed trades of one bucket with the net R ``results``, one hour apart, oldest first."""
    built = []
    for index, result in enumerate(results):
        closed = T0 + index * 3600 * NS_PER_S
        fields: dict[str, Any] = {
            "r_net": Decimal(result),
            "opened_utc_ns": closed - 60 * NS_PER_S,
            "closed_utc_ns": closed,
            **overrides,
        }
        built.append(make_outcome(**fields))
    return built


def upper_sqrt(value: Fraction, digits: int = 40) -> Fraction:
    """A square root of ``value`` at ``digits`` decimals, never below the exact one."""
    scale = 10**digits
    scaled = value * scale * scale
    root = isqrt(scaled.numerator // scaled.denominator)
    while Fraction(root * root) < scaled:
        root += 1
    return Fraction(root, scale)


def oracle_lcb(results: Sequence[int | str | Decimal], kappa: Fraction, z: Fraction) -> Fraction:
    """The plan's quarter Kelly on the lower bound of the mean, with exact arithmetic (except one
    upper square root): ``kappa max(0, mu - t s / sqrt(n)) / (s^2 + mu^2)``."""
    values = [Fraction(value) for value in results]
    n = len(values)
    mu = sum(values, Fraction(0)) / n
    var = sum(((v - mu) ** 2 for v in values), Fraction(0)) / (n - 1)
    t = z + (z**3 + z) / (4 * (n - 1))
    lower = mu - t * upper_sqrt(var / n)
    return kappa * max(Fraction(0), lower) / (var + mu * mu)


def state(cap: str, phase: KellyPhase = KellyPhase.ACTIVE, trades: int = 0) -> KellyState:
    return KellyState(phase=phase, cap=Decimal(cap), trades=trades, last_step_utc_ns=T0)


# --- KL-01: the Student quantile ------------------------------------------------------------------


def test_kl01_the_quantile_is_the_first_order_cornish_fisher_expansion() -> None:
    for n in (2, 50, 65, 100, 1000):
        expected = Z90 + (Z90**3 + Z90) / (4 * (n - 1))
        assert student_quantile(n, Decimal("1.2816")) == expected
    # n = 50: 1.2816 + 3.3866... / 196 = 1.29887870...
    assert f"{float(student_quantile(50, Decimal('1.2816'))):.8f}" == "1.29887870"
    with pytest.raises(ValueError, match="at least 2"):
        student_quantile(1, Decimal("1.2816"))


def test_kl01_only_the_90_percent_level_has_a_quantile() -> None:
    assert dict(KELLY_QUANTILES) == {Decimal("0.90"): Decimal("1.2816")}
    assert TERMS.quantile == Decimal("1.2816")
    with pytest.raises(ValueError, match="no normal quantile"):
        kelly_terms(LIMITS, make_method({"risk.inv.kelly_confidence": Decimal("0.95")}))


# --- KL-02: the lower-bound Kelly fraction ------------------------------------------------------


def test_kl02_golden_kelly_on_the_lower_bound() -> None:
    results = [2] * 30 + [-1] * 30
    value = kelly_lcb_fraction(
        [Decimal(r) for r in results], kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816")
    )
    exact = oracle_lcb(results, Fraction(1, 4), Z90)
    assert value == Decimal("0.024321247871")
    assert 0 <= exact - Fraction(value) < Fraction(1, 10**12)


def test_kl02_t_is_not_zero_a_positive_mean_with_a_negative_bound_has_no_edge() -> None:
    # mu = 0.9 / 11 > 0, but t s / sqrt(n) is about 0.53: the lower bound is below zero (with
    # t = 0 the bound would be the mean and the fraction positive)
    results = ["0.1"] * 9 + ["3", "-3"]
    assert oracle_lcb(results, KAPPA, Fraction(0)) > 0
    assert oracle_lcb(results, KAPPA, Z90) == 0
    assert kelly_lcb_fraction(
        [Decimal(r) for r in results], kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816")
    ) == Decimal(0)


def test_kl02_fewer_than_two_results_and_losers_have_no_edge() -> None:
    for results in ([], [Decimal(5)], [Decimal(-1)] * 80, [Decimal(0)] * 60):
        assert kelly_lcb_fraction(
            results, kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816")
        ) == Decimal(0)


def test_kl02_full_kelly_and_a_nan_are_refused() -> None:
    with pytest.raises(ValueError, match="full Kelly"):
        kelly_lcb_fraction([Decimal(1)] * 3, kelly_fraction=Decimal("0.6"), quantile=Decimal(1))
    with pytest.raises(ValueError, match="finite"):
        kelly_lcb_fraction(
            [Decimal("NaN"), Decimal(1)], kelly_fraction=Decimal("0.25"), quantile=Decimal(1)
        )
    with pytest.raises(ValueError, match="full Kelly"):
        dataclasses.replace(TERMS, kelly_fraction=Decimal("0.51"))


# --- KL-03: BOOTSTRAP ---------------------------------------------------------------------------


def test_kl03_a_new_bucket_starts_at_the_initial_fraction_or_its_book_below_it() -> None:
    fresh = kelly_start(TERMS, at_utc_ns=T0, pooled_cap=None)
    assert (fresh.phase, fresh.cap, fresh.trades) == (
        KellyPhase.BOOTSTRAP,
        LIMITS.initial_risk_fraction,
        0,
    )
    below = kelly_start(TERMS, at_utc_ns=T0, pooled_cap=Decimal("0.001"))
    assert below.cap == Decimal("0.001")
    above = kelly_start(TERMS, at_utc_ns=T0, pooled_cap=Decimal("0.004"))
    assert above.cap == LIMITS.initial_risk_fraction


def test_kl03_fewer_than_n_min_trades_stay_at_the_initial_fraction() -> None:
    fresh = kelly_start(TERMS, at_utc_ns=T0, pooled_cap=None)
    winners = outcomes([5] * (METHOD.kelly_n_min - 1))
    after = kelly_cap(
        fresh, winners, terms=TERMS, now_utc_ns=T0 + 2 * WEEK_NS, at_closed_equity_high=True,
        pooled_cap=None,
    )  # fmt: skip
    assert (after.phase, after.cap, after.trades) == (
        KellyPhase.BOOTSTRAP,
        LIMITS.initial_risk_fraction,
        METHOD.kelly_n_min - 1,
    )


def test_kl03_m41_the_cold_start_switch_never_takes_the_larger_kelly_after_a_loss() -> None:
    fresh = kelly_start(TERMS, at_utc_ns=T0, pooled_cap=None)
    history = outcomes([3, 3, 3, -1] * 12 + [3])  # 49 trades, a strong edge
    before = kelly_cap(
        fresh, history, terms=TERMS, now_utc_ns=T0, at_closed_equity_high=True, pooled_cap=None
    )
    assert before.phase is KellyPhase.BOOTSTRAP
    with_loss = outcomes([3, 3, 3, -1] * 12 + [3, -1])  # the 50th trade is a loss
    after = kelly_cap(
        before, with_loss, terms=TERMS, now_utc_ns=T0 + 2 * WEEK_NS, at_closed_equity_high=True,
        pooled_cap=None,
    )  # fmt: skip
    assert after.phase is KellyPhase.ACTIVE
    assert after.cap <= before.cap == LIMITS.initial_risk_fraction


# --- KL-04: NO_EDGE -------------------------------------------------------------------------------


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER])
def test_kl04_no_edge_keeps_learning_at_the_probe_outside_live(book: RiskBook) -> None:
    losers = outcomes([-1, "0.5"] * 30, book=book)
    after = kelly_cap(
        kelly_start(TERMS, at_utc_ns=T0, pooled_cap=None), losers, terms=TERMS, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert (after.phase, after.cap) == (KellyPhase.NO_EDGE, LIMITS.probe_risk_fraction)
    assert kelly_fraction_for(after, book) == (LIMITS.probe_risk_fraction, RiskCode.KELLY_NO_EDGE)


def test_kl04_no_edge_is_zero_in_live() -> None:
    losers = outcomes([-1, "0.5"] * 30, book=RiskBook.LIVE)
    after = kelly_cap(
        kelly_start(TERMS, at_utc_ns=T0, pooled_cap=None), losers, terms=TERMS, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert kelly_fraction_for(after, RiskBook.LIVE) == (Decimal(0), RiskCode.KELLY_NO_EDGE)
    for phase in (KellyPhase.BOOTSTRAP, KellyPhase.ACTIVE):
        assert kelly_fraction_for(state("0.003", phase), RiskBook.LIVE) == (Decimal("0.003"), None)


# --- KL-05: ACTIVE --------------------------------------------------------------------------------


def test_kl05_active_clamps_the_kelly_value_between_probe_and_the_per_trade_cap() -> None:
    strong = [2] * 30 + [-1] * 30
    start = state("0.05")  # a high cap: only the computed value decides
    # A per-trade cap below the raw Kelly value (0.0243), so the clamp binds; the registry
    # ceiling is now 0.10 (RISK-LIMITS-USER-20261127), above it.
    capped_terms = dataclasses.replace(TERMS, max_fraction=Decimal("0.005"))
    capped = kelly_cap(
        start, outcomes(strong), terms=capped_terms, now_utc_ns=T0, at_closed_equity_high=False,
        pooled_cap=None,
    )  # fmt: skip
    assert (capped.phase, capped.cap) == (KellyPhase.ACTIVE, capped_terms.max_fraction)
    inside = kelly_cap(
        start, outcomes(strong), terms=WIDE_TERMS, now_utc_ns=T0, at_closed_equity_high=False,
        pooled_cap=None,
    )  # fmt: skip
    assert inside.cap == Decimal("0.024321247871")
    floor = kelly_cap(
        start, outcomes(COUNTER), terms=TERMS, now_utc_ns=T0, at_closed_equity_high=False,
        pooled_cap=None,
    )  # fmt: skip
    assert floor.phase is KellyPhase.ACTIVE
    assert floor.cap == LIMITS.probe_risk_fraction


def test_kl05_a_tighter_working_cap_bounds_every_phase() -> None:
    tight = dataclasses.replace(TERMS, max_fraction=Decimal("0.0005"))
    fresh = kelly_start(tight, at_utc_ns=T0, pooled_cap=None)
    assert fresh.cap == Decimal("0.0005")
    losers = kelly_cap(
        fresh, outcomes([-1] * 60), terms=tight, now_utc_ns=T0, at_closed_equity_high=False,
        pooled_cap=None,
    )  # fmt: skip
    assert losers.cap == Decimal("0.0005")


# --- KL-06: the clamp and the step up ------------------------------------------------------------


def _grown(**overrides: Any) -> KellyState:
    """The cap after a strong bucket from 0.002, with every step-up condition met unless
    overridden."""
    arguments: dict[str, Any] = {
        "terms": TERMS,
        "now_utc_ns": T0 + WEEK_NS,
        "at_closed_equity_high": True,
        "pooled_cap": None,
    }
    arguments.update(overrides)
    results = arguments.pop("results", [2] * 30 + [-1] * 29 + [2])
    return kelly_cap(state("0.002"), outcomes(results), **arguments)


def test_kl06_a_step_up_is_at_most_a_quarter_per_week_with_every_condition() -> None:
    grown = _grown()
    assert grown.cap == Decimal("0.0025")  # 0.002 x 1.25, below the computed 0.005
    assert grown.last_step_utc_ns == T0 + WEEK_NS
    assert _grown(terms=WIDE_TERMS).cap == Decimal("0.0025")


def test_kl06_no_step_up_without_the_week_the_new_high_or_after_a_loss() -> None:
    assert _grown(now_utc_ns=T0 + WEEK_NS - 1).cap == Decimal("0.002")
    assert _grown(at_closed_equity_high=False).cap == Decimal("0.002")
    assert _grown(results=[2] * 30 + [-1] * 30).cap == Decimal("0.002")
    assert _grown(at_closed_equity_high=False).last_step_utc_ns == T0


def test_kl06_a_decrease_applies_at_once_and_the_clamp_holds_without_a_step() -> None:
    high = state("0.005")
    after = kelly_cap(
        high, outcomes(COUNTER), terms=TERMS, now_utc_ns=T0, at_closed_equity_high=False,
        pooled_cap=None,
    )  # fmt: skip
    assert after.cap == LIMITS.probe_risk_fraction
    same = kelly_cap(
        state("0.003"), outcomes([2] * 30 + [-1] * 30), terms=TERMS, now_utc_ns=T0,
        at_closed_equity_high=True, pooled_cap=None,
    )  # fmt: skip
    assert same.cap == Decimal("0.003")


def test_kl06_a_bucket_is_one_book_and_version_in_close_order() -> None:
    mixed = outcomes([1] * 3) + outcomes([1], book=RiskBook.LIVE)
    with pytest.raises(ValueError, match="one book and strategy version"):
        kelly_cap(state("0.002"), mixed, terms=TERMS, now_utc_ns=T0, at_closed_equity_high=True,
                  pooled_cap=None)  # fmt: skip
    with pytest.raises(ValueError, match="order they closed"):
        kelly_cap(state("0.002"), outcomes([1, 2])[::-1], terms=TERMS, now_utc_ns=T0,
                  at_closed_equity_high=True, pooled_cap=None)  # fmt: skip
    with pytest.raises(ValueError, match="never loses"):
        kelly_cap(state("0.002", trades=5), outcomes([1]), terms=TERMS, now_utc_ns=T0,
                  at_closed_equity_high=True, pooled_cap=None)  # fmt: skip


# --- KL-07: the LIVE counterexample and the decay ------------------------------------------------


def test_kl07_the_raw_kelly_rises_after_a_small_loss_but_the_cap_does_not() -> None:
    before = kelly_lcb_fraction(
        [Decimal(r) for r in COUNTER], kelly_fraction=Decimal("0.25"), quantile=Decimal("1.2816")
    )
    after = kelly_lcb_fraction(
        [Decimal(r) for r in [*COUNTER, "-0.001"]],
        kelly_fraction=Decimal("0.25"),
        quantile=Decimal("1.2816"),
    )
    assert before < after  # the LIVE counterexample: one more (tiny) loss raises the raw value
    assert oracle_lcb(COUNTER, KAPPA, Z90) < oracle_lcb([*COUNTER, "-0.001"], KAPPA, Z90)
    ladder = kelly_cap(
        state("0.05"), outcomes(COUNTER), terms=WIDE_TERMS, now_utc_ns=T0,
        at_closed_equity_high=True, pooled_cap=None,
    )  # fmt: skip
    assert ladder.cap == before
    next_ladder = kelly_cap(
        ladder, outcomes([*COUNTER, "-0.001"]), terms=WIDE_TERMS, now_utc_ns=T0 + 2 * WEEK_NS,
        at_closed_equity_high=True, pooled_cap=None,
    )  # fmt: skip
    assert next_ladder.cap == ladder.cap


def test_kl07_the_decay_takes_the_smaller_of_the_recent_and_the_whole_record() -> None:
    results: list[int | str | Decimal] = [2] * 40
    results += [-1] * 20 + [Decimal("0.2"), Decimal("-0.2")] * 50
    after = kelly_cap(
        state("0.05"), outcomes(results), terms=WIDE_TERMS, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert after.phase is KellyPhase.NO_EDGE  # the last 100 trades have no edge
    assert oracle_lcb(results, KAPPA, Z90) > 0  # the whole record still has one


# --- the brakes -----------------------------------------------------------------------------------


def test_vt02_the_vol_brake_is_the_ratio_clamped_to_the_floor_and_one() -> None:
    floor = LIMITS.vol_multiplier_floor
    assert vol_multiplier(sigma_ref=Decimal("0.02"), sigma_now=Decimal("0.04"), floor=floor) == (
        Decimal("0.5")
    )
    assert vol_multiplier(sigma_ref=Decimal("0.02"), sigma_now=Decimal("0.12"), floor=floor) == (
        floor
    )
    # M40: calmer than the reference never raises size above 1
    assert vol_multiplier(sigma_ref=Decimal("0.04"), sigma_now=Decimal("0.02"), floor=floor) == (
        Decimal(1)
    )
    assert vol_multiplier(sigma_ref=Decimal(1), sigma_now=Decimal(3), floor=Decimal("0.1")) == (
        Decimal("0.333333333333")
    )
    with pytest.raises(ValueError, match="above zero"):
        vol_multiplier(sigma_ref=Decimal(1), sigma_now=Decimal(0), floor=floor)


def test_vt03_the_drawdown_brake_falls_linearly_from_the_start_to_the_floor() -> None:
    limit = Decimal("0.10")  # curve fixture; the 25% ceiling is in test_risk_keys
    expect = {
        "0": Decimal(1),
        "0.03": Decimal(1),
        "0.065": Decimal("0.625"),
        "0.10": Decimal("0.25"),
        "0.5": Decimal("0.25"),
    }
    for drawdown, factor in expect.items():
        assert drawdown_multiplier(drawdown=Decimal(drawdown), limit=limit, method=METHOD) == factor
    assert drawdown_multiplier(drawdown=Decimal("0.04"), limit=Decimal("0.02"), method=METHOD) == (
        METHOD.brake_drawdown_floor
    )
    with pytest.raises(ValueError, match="negative"):
        drawdown_multiplier(drawdown=Decimal("-0.01"), limit=limit, method=METHOD)


def test_the_day_streak_and_resume_brakes_switch_at_their_thresholds() -> None:
    daily = Decimal("0.02")  # curve fixture; the 20% ceiling is in test_risk_keys
    assert day_multiplier(day_loss=Decimal("0.0099"), daily_limit=daily, method=METHOD) == 1
    assert day_multiplier(day_loss=Decimal("0.01"), daily_limit=daily, method=METHOD) == (
        Decimal("0.5")
    )
    assert day_multiplier(day_loss=Decimal("-0.05"), daily_limit=daily, method=METHOD) == 1
    assert streak_multiplier(consecutive_losses=4, method=METHOD) == 1
    assert streak_multiplier(consecutive_losses=5, method=METHOD) == Decimal("0.5")
    assert resume_multiplier(closed_since_release=None, method=METHOD) == 1
    assert resume_multiplier(closed_since_release=4, method=METHOD) == Decimal("0.5")
    assert resume_multiplier(closed_since_release=5, method=METHOD) == 1
    with pytest.raises(ValueError, match="integer"):
        streak_multiplier(consecutive_losses=-1, method=METHOD)


HOUR_MS: Final = 3_600_000
OPEN_MS: Final = 1_791_619_200_000


def _schedule() -> list[SessionSegment]:
    """A TradFi day: REGULAR for 8 h from ``OPEN_MS``, then NO_TRADING for 16 h."""
    return [
        SessionSegment(
            group=SessionGroup.EQUITY,
            session_type=SessionType.REGULAR,
            start_ms=OPEN_MS,
            end_ms=OPEN_MS + 8 * HOUR_MS,
        ),
        SessionSegment(
            group=SessionGroup.EQUITY,
            session_type=SessionType.NO_TRADING,
            start_ms=OPEN_MS + 8 * HOUR_MS,
            end_ms=OPEN_MS + 24 * HOUR_MS,
        ),
    ]


def test_the_session_brake_holds_within_an_hour_of_a_tradfi_transition() -> None:
    tradfi = ContractFamily.TRADIFI_PERPETUAL
    half = Decimal("0.5")
    cases = {
        OPEN_MS + 4 * HOUR_MS: Decimal(1),  # mid-session
        OPEN_MS + HOUR_MS: half,  # the open, one hour ago (edge included)
        OPEN_MS + HOUR_MS + 1: Decimal(1),
        OPEN_MS + 7 * HOUR_MS: half,  # one hour before the close
        OPEN_MS + 8 * HOUR_MS + 1: half,  # just after the close
        OPEN_MS + 12 * HOUR_MS: Decimal(1),  # deep in the closed segment
        OPEN_MS + 30 * HOUR_MS: half,  # no segment covers it
    }
    for moment, factor in cases.items():
        assert (
            session_multiplier(family=tradfi, segments=_schedule(), now_ms=moment, method=METHOD)
            == factor
        ), moment
    crypto = ContractFamily.CRYPTO_PERPETUAL
    assert session_multiplier(family=crypto, segments=[], now_ms=OPEN_MS, method=METHOD) == 1
    with pytest.raises(ValueError, match="known family"):
        session_multiplier(
            family=ContractFamily.UNKNOWN, segments=[], now_ms=OPEN_MS, method=METHOD
        )


# --- the effective fraction (KS-07) ---------------------------------------------------------------


def test_ks07_the_effective_fraction_is_the_braked_minimum_and_names_its_binding() -> None:
    def effective(**overrides: Any) -> tuple[Decimal, RiskCode | None]:
        arguments: dict[str, Any] = {
            "requested": Decimal("0.004"),
            "kelly_cap": Decimal("0.005"),
            "per_trade_cap": Decimal("0.005"),
            "multipliers": (),
            "reentry_cap": None,
        }
        arguments.update(overrides)
        result = effective_risk_fraction(**arguments)
        return result.fraction, result.binding

    assert effective() == (Decimal("0.004"), None)
    assert effective(multipliers=(Decimal("0.5"), Decimal("0.5"))) == (Decimal("0.001"), None)
    assert effective(kelly_cap=Decimal("0.0025")) == (
        Decimal("0.0025"),
        RiskCode.LIMIT_RISK_PER_TRADE,
    )
    assert effective(requested=Decimal("0.01")) == (
        Decimal("0.005"),
        RiskCode.LIMIT_RISK_PER_TRADE,
    )
    assert effective(kelly_cap=Decimal(0)) == (Decimal(0), RiskCode.KELLY_NO_EDGE)
    assert effective(reentry_cap=Decimal("0.003")) == (Decimal("0.003"), RiskCode.INV_LOSS_CHASING)
    assert effective(reentry_cap=Decimal("0.004")) == (Decimal("0.004"), None)
    assert effective(multipliers=(Decimal(1) / 3,)) == (Decimal("0.001333333333"), None)
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        effective(multipliers=(Decimal("1.01"),))


def test_a_notional_request_becomes_the_risk_it_implies() -> None:
    # 0.25 of equity at 82,760 with a loss of 1,333.40 per unit: 0.25 x 1333.4 / 82760
    assert notional_to_risk_fraction(
        Decimal("0.25"), loss_per_unit=Decimal("1333.4"), unit_notional=Decimal(82760)
    ) == Decimal("0.004027912034")


# --- the stop sanity and the liquidation requirement ----------------------------------------------


def test_the_stop_distance_takes_the_slipped_stop_and_rounds_up() -> None:
    d = stop_distance_fraction(
        side=LONG,
        entry_price=Decimal("82760.00"),
        stop_price=Decimal("81518.60"),
        stop_slippage=Decimal(10),
        slippage_k=METHOD.slippage_k,
    )
    exact = (Fraction("82760.00") - Fraction("81498.60")) / Fraction("82760.00")
    assert Fraction(d) >= exact > Fraction(d) - Fraction(1, 10**12)
    short = stop_distance_fraction(
        side=SHORT,
        entry_price=Decimal(100),
        stop_price=Decimal(110),
        stop_slippage=Decimal(1),
        slippage_k=Decimal(2),
    )
    assert short == Decimal("0.12")
    with pytest.raises(ValueError, match="loss side"):
        stop_distance_fraction(
            side=LONG,
            entry_price=Decimal(100),
            stop_price=Decimal(110),
            stop_slippage=Decimal(0),
            slippage_k=Decimal(2),
        )


def test_the_stop_is_too_tight_below_one_and_a_half_atr_or_four_round_trips() -> None:
    assert METHOD.stop_min_atr_multiple == Decimal("1.5")  # plan amendment 6
    cost = round_trip_cost_fraction(
        entry_fee_rate=Decimal("0.0005"), exit_fee_rate=Decimal("0.0005")
    )
    assert cost == Decimal("0.0010")
    assert round_trip_cost_fraction(
        entry_fee_rate=Decimal("-0.0001"), exit_fee_rate=Decimal("0.0005")
    ) == Decimal("0.0005")

    def sanity(stop: str, atr: AtrEstimate = ATR_OK, swing: str | None = None) -> RiskCode | None:
        return stop_sanity(
            entry_price=Decimal(100_000), stop_price=Decimal(stop),
            swing_price=None if swing is None else Decimal(swing), atr=atr,
            round_trip_cost=cost, method=METHOD,
        )  # fmt: skip

    # 1.5 x ATR 400 = 600 below the entry; 4 x 0.10% = 400: the ATR term binds at 600
    assert sanity("99401") is RiskCode.STOP_TOO_TIGHT
    assert sanity("99400") is None
    # a calm ATR of 100: 1.5 x 100 = 150 below the cost term, which binds at 400
    calm_atr = AtrEstimate(quality=VolQuality.OK, atr=Decimal(100), bars=200)
    assert sanity("99601", calm_atr) is RiskCode.STOP_TOO_TIGHT
    assert sanity("99600", calm_atr) is None
    # a short: 1.5 x ATR 2,000 = 3,000 above the entry
    wide_atr = AtrEstimate(quality=VolQuality.OK, atr=Decimal(2000), bars=200)
    assert sanity("102999", wide_atr) is RiskCode.STOP_TOO_TIGHT
    assert sanity("103000", wide_atr) is None
    stale = AtrEstimate(quality=VolQuality.STALE, atr=None, bars=10)
    assert sanity("90000", stale) is RiskCode.STATS_UNAVAILABLE
    # review A-math F1: entry 100, ATR 2: a stop at 98 is one ATR away, too tight; 97 is 1.5
    two = AtrEstimate(quality=VolQuality.OK, atr=Decimal(2), bars=200)
    for stop, expected in (("98", RiskCode.STOP_TOO_TIGHT), ("97", None)):
        got = stop_sanity(
            entry_price=Decimal(100), stop_price=Decimal(stop), swing_price=None, atr=two,
            round_trip_cost=Decimal("0.001"), method=METHOD,
        )  # fmt: skip
        assert got is expected


def test_the_stop_lies_beyond_the_recent_swing() -> None:
    def sanity(stop: str, swing: str | None) -> RiskCode | None:
        return stop_sanity(
            entry_price=Decimal(100_000), stop_price=Decimal(stop),
            swing_price=None if swing is None else Decimal(swing), atr=ATR_OK,
            round_trip_cost=Decimal("0.0001"), method=METHOD,
        )  # fmt: skip

    # a long: the stop must lie below the swing low; at it or above is too tight
    assert sanity("99000", "99000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("99300", "99000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("98999", "99000") is None
    # a short: above the swing high
    assert sanity("101000", "101000") is RiskCode.STOP_TOO_TIGHT
    assert sanity("101001", "101000") is None
    # no swing level in the plan: only the ATR and cost terms decide
    assert sanity("99400", None) is None
    with pytest.raises(ValueError, match="swing"):
        sanity("99000", "0")


def test_the_liquidation_requirement_is_the_largest_of_its_four_terms() -> None:
    # B = 3 stop distances BEYOND the stop (plan amendments 6 and 7): 4 x d from the entry
    def required(distance: str, sigma: str, open_move: str | None = None) -> Decimal:
        return liquidation_requirement(
            stop_distance=Decimal(distance), sigma_d=Decimal(sigma), limits=LIMITS,
            open_move=None if open_move is None else Decimal(open_move),
        )  # fmt: skip

    assert required("0.03", "0.01") == Decimal("0.12")  # (3 + 1) x 0.03
    assert required("0.01", "0.025") == Decimal("0.1")  # 4 sigma
    assert required("0.01", "0.01") == Decimal("0.08")  # the minimum distance
    assert required("0.01", "0.01", "0.12") == Decimal("0.12")  # the TradFi reopen move


# --- the leverage choice (D-04) -------------------------------------------------------------------

BTC_TABLE: Final = synthetic_paper_table(BTC, ContractFamily.CRYPTO_PERPETUAL)


def case(**overrides: Any) -> LeverageCase:
    """A BTCUSDT long of 0.030 at 82,760 (2,482.80 USD) on the synthetic crypto brackets, at the
    registry's caps and a 10,000 USD equity."""
    assert BTC_TABLE is not None
    fields: dict[str, Any] = {
        "side": LONG,
        "model": MarginModel.BINANCE_USDM,
        "table": BTC_TABLE,
        "quantity": Decimal("0.030"),
        "entry_price": Decimal("82760.00"),
        "step": Decimal("0.001"),
        "tick": Decimal("0.10"),
        "contract_size": None,
        "contract_value": None,
        "venue_terms": None,
        "leverage_caps": (LIMITS.max_leverage, 5),
        "requirement": LIMITS.min_liq_distance_fraction,
        "stress_move": Decimal("0.05"),
        "margin_type": MarginType.ISOLATED,
        "equity": Decimal(10_000),
        "margin_cap_fraction": LIMITS.max_margin_fraction,
        "margin_used": Decimal(0),
        "stress_cap_fraction": LIMITS.max_position_stress_fraction,
        "existing_leverage": None,
    }
    fields.update(overrides)
    return LeverageCase(**fields)


def test_lq03_the_smallest_leverage_that_fits_the_margin_budget() -> None:
    # stress 2,482.80 x 0.05 = 124.14 <= 300: only the margin decides; budget 6,000 - 5,000
    choice = choose_leverage(case(margin_used=Decimal(5000)))
    assert (choice.leverage, choice.lowest_feasible, choice.highest_allowed) == (3, 3, 5)
    assert (choice.quantity, choice.notional, choice.binding) == (
        Decimal("0.030"),
        Decimal("2482.800"),
        None,
    )
    assert choose_leverage(case()).leverage == 1
    assert choice.liquidation is not None
    assert choice.liquidation.status is LiquidationStatus.PRICE


def test_lq03_the_stress_share_raises_the_leverage_isolated_bounds_the_loss() -> None:
    # stress 2,482.80 x 0.30 = 744.84 > 300: L >= 2482.8 / 300, so 9 > L_hi 5: N is clipped to
    # 300 / min(0.30, 1/5) = 1,500 USD, 0.018 BTC at the step
    choice = choose_leverage(case(stress_move=Decimal("0.30")))
    assert (choice.lowest_feasible, choice.highest_allowed, choice.leverage) == (9, 5, 5)
    assert (choice.quantity, choice.binding) == (Decimal("0.018"), RiskCode.LIMIT_STRESS_LOSS)
    roomy = choose_leverage(case(stress_move=Decimal("0.30"), leverage_caps=(10,)))
    assert (roomy.leverage, roomy.quantity, roomy.binding) == (9, Decimal("0.030"), None)


def test_lq03_a_spent_margin_budget_clips_or_refuses() -> None:
    clipped = choose_leverage(case(margin_used=Decimal(5800), leverage_caps=(5,)))
    # budget 200 x 5 = 1,000 USD: 0.012 BTC (993.12)
    assert (clipped.leverage, clipped.quantity, clipped.binding) == (
        5,
        Decimal("0.012"),
        RiskCode.LIMIT_MARGIN_BUDGET,
    )
    spent = choose_leverage(case(margin_used=Decimal(6000)))
    assert (spent.leverage, spent.quantity, spent.binding) == (
        None,
        Decimal(0),
        RiskCode.LIMIT_MARGIN_BUDGET,
    )


def test_lq03_the_caps_bound_the_search_and_the_requirement_lowers_it() -> None:
    assert choose_leverage(case(leverage_caps=(2,), margin_used=Decimal(5900))).leverage == 2
    # a 25% requirement: 5x liquidates about 19.2% away, 4x 24.2%, 3x 32.7%: L_hi is 3
    far = choose_leverage(case(requirement=Decimal("0.25"), margin_used=Decimal(5500)))
    assert (far.highest_allowed, far.leverage) == (3, 3)
    assert far.liq_distance is not None
    assert far.liq_distance >= Decimal("0.25")
    nothing = choose_leverage(case(requirement=Decimal("0.999")))
    assert (nothing.leverage, nothing.binding) == (1, None)  # a 1x long is never liquidated
    short = choose_leverage(case(side=SHORT, requirement=Decimal("0.999")))
    assert (short.leverage, short.binding) == (None, RiskCode.LIMIT_LIQUIDATION_BUFFER)


def test_lq03_the_bracket_maximum_at_the_notional_caps_the_leverage() -> None:
    # 0.73 BTC is 60,414.80 USD: the second synthetic tier, 10x at most; a 20x request
    big = choose_leverage(
        case(quantity=Decimal("0.73"), leverage_caps=(20,), stress_move=Decimal("0.01"),
             equity=Decimal(1_000_000), margin_used=Decimal(594_000)),
    )  # fmt: skip
    assert big.highest_allowed == 10


def test_lq04_an_unknown_maintenance_rate_or_cum_rejects() -> None:
    beyond = choose_leverage(case(quantity=Decimal(13)))  # 1,075,880 USD: above the last cap
    assert (beyond.leverage, beyond.binding) == (None, RiskCode.CALC_FAILURE)
    unknown_cum = BracketTable(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        source=BracketSource.SIGNED_READ,
        basis=BracketBasis.QUANTITY,
        tiers=(
            BracketTier(
                floor=Decimal(0),
                cap=Decimal(100),
                maint_margin_ratio=Decimal("0.01"),
                cum=Decimal(5),
                max_leverage=20,
            ),
        ),
        as_of_utc_ns=T0,
    )
    refused = choose_leverage(case(table=unknown_cum))
    assert (refused.leverage, refused.binding) == (None, RiskCode.CALC_FAILURE)


def test_lq05_leverage_never_changes_the_notional_of_the_risk_caps() -> None:
    for margin_used in (Decimal(0), Decimal(3000), Decimal(5000), Decimal(5500)):
        choice = choose_leverage(case(margin_used=margin_used))
        assert choice.quantity == Decimal("0.030")
        assert choice.notional == Decimal("2482.800")


def test_lq06_an_add_keeps_at_least_the_held_leverage() -> None:
    held = choose_leverage(case(existing_leverage=4))
    assert held.leverage == 4
    above = choose_leverage(case(existing_leverage=5, requirement=Decimal("0.25")))
    assert (above.leverage, above.binding) == (None, RiskCode.LIMIT_LIQUIDATION_BUFFER)


def test_the_inverse_requirement_uses_the_inverse_liquidation() -> None:
    # COIN-M long, 100 contracts of 100 USD at 50,000: at 3x the inverse long liquidates about
    # 24% away (a linear long about 33%); a 30% requirement allows 2x only
    btc_perp = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
    table = synthetic_paper_table(btc_perp, ContractFamily.COIN_M_PERPETUAL)
    inverse = case(
        model=MarginModel.BINANCE_COINM, table=table, quantity=Decimal(100),
        entry_price=Decimal(50_000), step=Decimal(1), contract_size=Decimal(100),
        requirement=Decimal("0.30"), leverage_caps=(3,), margin_used=Decimal(5900),
    )  # fmt: skip
    choice = choose_leverage(inverse)
    assert choice.highest_allowed == 2
    linear_twin = case(
        quantity=Decimal("0.2"), entry_price=Decimal(50_000), requirement=Decimal("0.30"),
        leverage_caps=(3,), margin_used=Decimal(5900),
    )  # fmt: skip
    assert choose_leverage(linear_twin).highest_allowed == 3


def test_crossed_margin_gets_no_leverage_credit_for_the_stress_share() -> None:
    crossed = choose_leverage(case(stress_move=Decimal("0.30"), margin_type=MarginType.CROSSED))
    # 300 / 0.30 = 1,000 USD: 0.012 BTC
    assert (crossed.quantity, crossed.binding) == (Decimal("0.012"), RiskCode.LIMIT_STRESS_LOSS)


def test_the_venue_rows_choose_on_their_own_estimate() -> None:
    bybit = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    table = synthetic_paper_table(bybit, ContractFamily.CRYPTO_PERPETUAL)
    terms = VenueMarginTerms(taker_fee_rate=Decimal("0.00055"), extra_margin=Decimal(0))
    choice = choose_leverage(
        case(model=MarginModel.BYBIT_LINEAR, table=table, venue_terms=terms,
             margin_used=Decimal(5500)),
    )  # fmt: skip
    assert (choice.leverage, choice.quantity) == (5, Decimal("0.030"))
    with pytest.raises(ValueError, match="contract size"):
        choose_leverage(case(contract_size=Decimal(100)))


# --- RK-54 and RK-55 ------------------------------------------------------------------------------


def test_rk54_a_loss_on_the_instrument_clips_a_reentry_within_the_window() -> None:
    now = T0 + 3600 * NS_PER_S
    loss = make_outcome(
        quantity=Decimal("0.020"), risk_fraction=Decimal("0.003"), closed_utc_ns=T0,
        opened_utc_ns=T0 - NS_PER_S,
    )  # fmt: skip
    clip = reentry_clip([loss], key=BTC, now_utc_ns=now, method=METHOD)
    assert clip is not None
    assert (clip.quantity, clip.risk_fraction) == (Decimal("0.020"), Decimal("0.003"))
    window = METHOD.martingale_window_s * NS_PER_S
    assert reentry_clip([loss], key=BTC, now_utc_ns=T0 + window - 1, method=METHOD) is not None
    assert reentry_clip([loss], key=BTC, now_utc_ns=T0 + window, method=METHOD) is None
    assert reentry_clip([loss], key=ETH, now_utc_ns=now, method=METHOD) is None


def test_rk54_a_later_trade_at_or_above_zero_ends_the_clip_and_losses_take_the_smallest() -> None:
    def closed(at: int, r: int, quantity: str, fraction: str) -> TradeOutcome:
        return make_outcome(
            r_net=Decimal(r), quantity=Decimal(quantity), risk_fraction=Decimal(fraction),
            opened_utc_ns=T0 + at - NS_PER_S, closed_utc_ns=T0 + at,
        )  # fmt: skip

    now = T0 + 10 * NS_PER_S
    first, second = closed(1, -1, "0.020", "0.004"), closed(2, -1, "0.030", "0.002")
    clip = reentry_clip([second, first], key=BTC, now_utc_ns=now, method=METHOD)
    assert clip is not None
    assert (clip.quantity, clip.risk_fraction) == (Decimal("0.020"), Decimal("0.002"))
    breakeven = closed(3, 0, "0.030", "0.002")
    assert reentry_clip([first, second, breakeven], key=BTC, now_utc_ns=now, method=METHOD) is None


def test_rk55_an_add_on_the_loss_side_of_the_combined_entry_averages_down() -> None:
    # a pyramid: 0.010 held at 90, 0.010 added at 100 (entry 95)
    legs = [(Decimal("0.010"), Decimal(90)), (Decimal("0.010"), Decimal(100))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(94), legs=legs, contract_size=None)
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(96), legs=legs, contract_size=None)
    # a short held at 100 adding at 90 (entry 95)
    short_legs = [(Decimal("0.010"), Decimal(100)), (Decimal("0.010"), Decimal(90))]
    assert add_on_loss_side(side=SHORT, mark_price=Decimal(96), legs=short_legs, contract_size=None)
    assert not add_on_loss_side(
        side=SHORT, mark_price=Decimal(94), legs=short_legs, contract_size=None
    )
    # inverse: the harmonic entry of 100 @ 50 and 100 @ 100 is 66.67, not the arithmetic 75
    inverse = [(Decimal(100), Decimal(50)), (Decimal(100), Decimal(100))]
    assert not add_on_loss_side(
        side=LONG, mark_price=Decimal(70), legs=inverse, contract_size=Decimal(10)
    )
    assert add_on_loss_side(side=LONG, mark_price=Decimal(70), legs=inverse, contract_size=None)


def test_rk55_a_losing_held_position_or_an_add_below_its_entry_averages_down() -> None:
    # review A-math F2: long 1 @ 100, mark 90 (losing), a LIMIT add of 10 @ 50: the combined
    # entry 54.55 lies below the mark, yet this is averaging down
    far = [(Decimal(1), Decimal(100)), (Decimal(10), Decimal(50))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(90), legs=far, contract_size=None)
    # the held position losing, the add above the mark: refused as well
    above = [(Decimal(1), Decimal(100)), (Decimal(1), Decimal(120))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(99), legs=above, contract_size=None)
    # a winning long (held 90, mark 100) adding at a LIMIT 85 below its held entry
    dip = [(Decimal(1), Decimal(90)), (Decimal("0.1"), Decimal(85))]
    assert add_on_loss_side(side=LONG, mark_price=Decimal(100), legs=dip, contract_size=None)
    # the mirror for a short: held 110, mark 100, adding at 115
    rise = [(Decimal(1), Decimal(110)), (Decimal("0.1"), Decimal(115))]
    assert add_on_loss_side(side=SHORT, mark_price=Decimal(100), legs=rise, contract_size=None)
    with pytest.raises(ValueError, match="held legs and the add"):
        add_on_loss_side(side=LONG, mark_price=Decimal(90), legs=far[:1], contract_size=None)


def test_rk55_a_mark_exactly_at_an_entry_is_not_on_its_loss_side() -> None:
    legs = [(Decimal(1), Decimal(90)), (Decimal(1), Decimal(100))]  # combined 95
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(95), legs=legs, contract_size=None)
    flat = [(Decimal(1), Decimal(100)), (Decimal(1), Decimal(100))]
    assert not add_on_loss_side(side=LONG, mark_price=Decimal(100), legs=flat, contract_size=None)
    assert not add_on_loss_side(side=SHORT, mark_price=Decimal(100), legs=flat, contract_size=None)


# --- review A-mutation of 2026-10-18 ------------------------------------------------------------


def test_kl05_a_working_cap_below_the_probe_bounds_no_edge_too() -> None:
    tight = dataclasses.replace(TERMS, max_fraction=Decimal("0.0005"))
    assert Fraction(tight.probe_fraction) > Fraction(tight.max_fraction)
    no_edge = kelly_cap(
        state("0.05"), outcomes([-1] * 60), terms=tight, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert (no_edge.phase, no_edge.cap) == (KellyPhase.NO_EDGE, Decimal("0.0005"))
    assert kelly_fraction_for(no_edge, RiskBook.PAPER) == (
        Decimal("0.0005"),
        RiskCode.KELLY_NO_EDGE,
    )
    tiny = kelly_cap(
        state("0.05"), outcomes(COUNTER), terms=tight, now_utc_ns=T0,
        at_closed_equity_high=False, pooled_cap=None,
    )  # fmt: skip
    assert (tiny.phase, tiny.cap) == (KellyPhase.ACTIVE, Decimal("0.0005"))


def _exact_decimal(value: Fraction) -> Decimal:
    exact = Context(prec=200)
    return exact.divide(Decimal(value.numerator), Decimal(value.denominator))


def test_kl02_the_square_root_is_moved_up_so_an_exact_grid_value_comes_out_below() -> None:
    # two results t + 2 and t (n = 2, t the quantile for one degree of freedom): mu = t + 1,
    # s^2 = 2, sqrt(s^2 / n) = 1 exactly, so mu_LB = 1; kappa = 0.01 (s^2 + mu^2) makes the exact
    # fraction 0.01. The root is taken one unit UP, so mu_LB and the fraction come out a hair
    # below and the cut gives one quantum less (a root moved down would give 0.01 itself).
    z = Fraction("1.2816")
    t = z + (z**3 + z) / 4
    mu = t + 1
    kappa = Fraction(1, 100) * (2 + mu * mu)
    got = kelly_lcb_fraction(
        [_exact_decimal(t + 2), _exact_decimal(t)],
        kelly_fraction=_exact_decimal(kappa),
        quantile=Decimal("1.2816"),
    )
    assert got == Decimal("0.009999999999")


def test_the_isolated_wallet_of_the_estimate_is_cut_down() -> None:
    assert BTC_TABLE is not None
    # 0.031 BTC at 82,760 is 2,565.56 USD; the margin budget 1,000 gives 3x, whose wallet
    # 855.18666... is cut down to 855.18666666 (the nearer liquidation, the safe side)
    choice = choose_leverage(
        case(quantity=Decimal("0.031"), margin_used=Decimal(5000), tick=Decimal("0.00000001"))
    )
    assert choice.leverage == 3

    def estimate(wallet: str) -> Any:
        return liquidation_price(
            BTC_TABLE, model=MarginModel.BINANCE_USDM, side=LONG, quantity=Decimal("0.031"),
            entry_price=Decimal("82760.00"), wallet=Decimal(wallet), contract_size=None,
            contract_value=None, tick=Decimal("0.00000001"), cross=None, venue_terms=None,
        )  # fmt: skip

    assert choice.liquidation == estimate("855.18666666")
    assert estimate("855.18666667") != estimate("855.18666666")


def test_a_bracket_size_off_the_decimal_grid_takes_the_tier_above() -> None:
    # 1 contract of 100 USD at 300 is 1/3 BTC: rounded UP to 0.33333334, the second tier (10x),
    # never down into the laxer first tier (20x)
    table = BracketTable(
        symbol="BTCUSD_PERP",
        venue=ContractVenue.COIN_M,
        source=BracketSource.SIGNED_READ,
        basis=BracketBasis.QUANTITY,
        tiers=(
            BracketTier(
                floor=Decimal(0), cap=Decimal("0.33333334"), maint_margin_ratio=Decimal("0.01"),
                cum=Decimal(0), max_leverage=20,
            ),
            BracketTier(
                floor=Decimal("0.33333334"), cap=Decimal(1000),
                maint_margin_ratio=Decimal("0.02"), cum=Decimal("0.0033333334"), max_leverage=10,
            ),
        ),
        as_of_utc_ns=T0,
    )  # fmt: skip
    tier = bracket_for(table, Decimal("0.33333334"))
    assert tier is not None
    assert tier.max_leverage == 10
    choice = choose_leverage(
        case(model=MarginModel.BINANCE_COINM, table=table, quantity=Decimal(1),
             entry_price=Decimal(300), step=Decimal(1), contract_size=Decimal(100),
             requirement=Decimal("0.001"), leverage_caps=(20,)),
    )  # fmt: skip
    assert choice.highest_allowed == 10


def test_a_liquidation_exactly_at_the_requirement_meets_it() -> None:
    assert BTC_TABLE is not None
    # 0.03 BTC at 100,000: the 5x estimate's distance is a short decimal; as the requirement it
    # is met (L_hi 5), a hair more is not (L_hi 4)
    entry = Decimal(100_000)
    five = liquidation_price(
        BTC_TABLE, model=MarginModel.BINANCE_USDM, side=LONG, quantity=Decimal("0.03"),
        entry_price=entry, wallet=Decimal(600), contract_size=None, contract_value=None,
        tick=Decimal("0.10"), cross=None, venue_terms=None,
    )  # fmt: skip
    assert five.price is not None
    distance = (entry - five.price) / entry
    exact = choose_leverage(case(quantity=Decimal("0.03"), entry_price=entry, requirement=distance))
    assert exact.highest_allowed == 5
    above = choose_leverage(
        case(quantity=Decimal("0.03"), entry_price=entry, requirement=distance + Decimal("1E-9"))
    )
    assert above.highest_allowed == 4


def test_lq03_the_stress_share_binds_a_tie_with_the_margin_budget() -> None:
    # CROSSED: the stress cap 300 / 0.30 = 1,000 USD and the margin room (6,000 - 5,800) x 5 =
    # 1,000 USD tie at L_hi 5; D-04: the stress share names the clip
    tie = choose_leverage(
        case(stress_move=Decimal("0.30"), margin_type=MarginType.CROSSED,
             margin_used=Decimal(5800), leverage_caps=(5,)),
    )  # fmt: skip
    assert (tie.leverage, tie.quantity, tie.binding) == (
        5,
        Decimal("0.012"),
        RiskCode.LIMIT_STRESS_LOSS,
    )
