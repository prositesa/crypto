"""H6 funding policy contracts; native booking still belongs to original Core."""

from decimal import Decimal, localcontext

import pytest

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.exchange_models import Side
from trader_domain.paper_queue import QueueProfile
from trader_domain.venue_funding_policy import FundingPolicy

D = Decimal


def policy(name: QueueProfile) -> FundingPolicy:
    return FundingPolicy(
        model_version="h6-funding-original", profile=name, boundary_ns=15_000_000_000
    )


@pytest.mark.parametrize(
    ("profile_name", "side", "history_rate", "expected_rate", "expected_income"),
    [
        ("BASE", Side.BUY, "0.003", "0.003", "-0.3"),
        ("BASE", Side.BUY, "-0.003", "-0.003", "0.3"),
        ("BASE", Side.SELL, "0.003", "0.003", "0.3"),
        ("BASE", Side.SELL, "-0.003", "-0.003", "-0.3"),
        ("STRESS", Side.BUY, "0.003", "0.003", "-0.3"),
        ("STRESS", Side.BUY, "-0.003", "0.003", "-0.3"),
        ("STRESS", Side.SELL, "0.003", "-0.003", "-0.3"),
        ("STRESS", Side.SELL, "-0.003", "-0.003", "-0.3"),
    ],
)
def test_selected_rate_reuses_original_native_booking_without_a_second_amount_formula(
    profile_name: QueueProfile,
    side: Side,
    history_rate: str,
    expected_rate: str,
    expected_income: str,
) -> None:
    selected = policy(profile_name).rate_for(side, D(history_rate), gap_max_abs_rate=None)
    assert selected.source == "HISTORY_ROW"
    assert selected.effective_rate == D(expected_rate)
    assert selected.policy_ref == "h6-funding-original"
    assert selected.profile == profile_name
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    entry = engine.accept(order(engine.profile, side=side))
    assert entry.executed_quantity == 1
    before = engine.wallet
    assert selected.effective_rate is not None
    income = engine.funding("actual-h6-selected-rate", selected.effective_rate, utc_ns=NOW)
    assert income.amount == D(expected_income)
    assert engine.wallet == before + D(expected_income)
    assert income.income_type == "FUNDING_FEE"
    assert len(engine.income) == 1


@pytest.mark.parametrize(
    ("offset_ns", "expected"),
    [
        (-15_000_000_001, False),
        (-15_000_000_000, True),
        (0, True),
        (15_000_000_000, True),
        (15_000_000_001, False),
    ],
)
def test_stress_window_is_inclusive_fifteen_seconds_on_the_original_jittered_time(
    offset_ns: int, expected: bool
) -> None:
    funding_ns = 1_583_884_800_001_000_000
    selected = policy("STRESS").window(funding_ns)
    assert selected.funding_ns == funding_ns
    assert selected.first_exposure_ns == 1_583_884_785_001_000_000
    assert selected.last_exposure_ns == 1_583_884_815_001_000_000
    assert selected.contains_ns(funding_ns + offset_ns) is expected


def test_base_window_only_selects_the_original_settlement_instant() -> None:
    selected = policy("BASE").window(1_583_884_800_001_000_000)
    assert selected.first_exposure_ns == selected.funding_ns == selected.last_exposure_ns
    assert selected.contains_ns(1_583_884_800_001_000_000)
    assert not selected.contains_ns(1_583_884_800_000_999_999)
    assert not selected.contains_ns(1_583_884_800_001_000_001)


@pytest.mark.parametrize(
    ("name", "side", "expected"),
    [
        ("BASE", Side.BUY, "0.004"),
        ("BASE", Side.SELL, "-0.004"),
        ("STRESS", Side.BUY, "0.004"),
        ("STRESS", Side.SELL, "-0.004"),
    ],
)
def test_supplied_gap_maximum_is_adverse_in_both_profiles(
    name: QueueProfile, side: Side, expected: str
) -> None:
    selected = policy(name).rate_for(side, None, gap_max_abs_rate=D("0.004"))
    assert selected.source == "SUPPLIED_GAP_MAX"
    assert selected.effective_rate == D(expected)
    unknown = policy(name).rate_for(side, None, gap_max_abs_rate=None)
    assert unknown.source == "UNKNOWN"
    assert unknown.effective_rate is None


def test_real_zero_and_missing_are_distinct_and_sign_selection_is_context_independent() -> None:
    with localcontext() as context:
        context.prec = 1
        selected = policy("STRESS").rate_for(Side.SELL, D("0.0123456789"), gap_max_abs_rate=None)
    assert selected.effective_rate == D("-0.0123456789")
    zero = policy("BASE").rate_for(Side.BUY, D("0"), gap_max_abs_rate=None)
    assert zero.source == "HISTORY_ROW"
    assert zero.effective_rate == 0
    assert policy("BASE").rate_for(Side.BUY, None, gap_max_abs_rate=None).effective_rate is None


def test_invalid_consumed_gap_maximum_and_unknown_side_are_visible() -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        policy("BASE").rate_for(Side.BUY, None, gap_max_abs_rate=D("-0.001"))
    with pytest.raises(ValueError, match="actual BUY or SELL"):
        policy("STRESS").rate_for(Side.UNKNOWN, D("0.001"), gap_max_abs_rate=None)
