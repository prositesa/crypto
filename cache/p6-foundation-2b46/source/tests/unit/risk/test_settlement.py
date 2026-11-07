"""KR1 exact FX conversion and the held basis state, including boundary mutations K1-1..14."""

from decimal import Decimal, Inexact, localcontext
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_domain.clock import ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.settlement import (
    BasisState,
    FxRole,
    SettlementAsset,
    SettlementLimits,
    SettlementQuote,
    basis_state,
    entry_code,
    fx_factor,
    to_aggregate_unit,
    two_leg_code,
)

LIMITS = SettlementLimits(
    max_usdt_usd_basis=Decimal("0.02"),
    two_leg_max_basis=Decimal("0.01"),
    quote_max_age_ms=120_000,
    clear_s=3600,
)


def quote(price: str, at_ms: int = 0) -> SettlementQuote:
    return SettlementQuote(usdt_usd=Decimal(price), source="recorded.index", as_of_ms=at_ms)


@given(st.integers(min_value=900_000, max_value=1_100_000))
def test_factors_match_fraction_oracle_across_the_full_basis_range(millionths: int) -> None:
    price = Fraction(millionths, 1_000_000)
    observed = quote(str(Decimal(millionths).scaleb(-6)))
    equity = min(Fraction(1), 1 / price)
    exposure = max(Fraction(1), 1 / price)
    for role in FxRole:
        expected = equity if role in {FxRole.EQUITY, FxRole.REFERENCE, FxRole.FLOW} else exposure
        assert fx_factor(SettlementAsset.USD, role, observed, None, 0, LIMITS) == expected
    assert equity <= 1 <= exposure


@pytest.mark.parametrize("price", ["0.95", "1.05"])
@pytest.mark.parametrize(("at_ms", "now_ms"), [(0, 120_001), (1, 0), (0, 120_000)])
def test_quote_age_boundaries_and_worse_last_price(price: str, at_ms: int, now_ms: int) -> None:
    observed = quote("1", at_ms)
    fresh = 0 <= now_ms - at_ms <= 120_000
    last = Fraction(price)
    for role in FxRole:
        down = role in {FxRole.EQUITY, FxRole.REFERENCE, FxRole.FLOW}
        expected = (
            Fraction(1)
            if fresh
            else (
                min(Fraction(50, 51), 1, 1 / last) if down else max(Fraction(50, 49), 1, 1 / last)
            )
        )
        assert (
            fx_factor(SettlementAsset.USD, role, observed, Decimal(price), now_ms, LIMITS)
            == expected
        )
        if not fresh:
            assert (
                fx_factor(SettlementAsset.USD, role, None, Decimal(price), now_ms, LIMITS)
                == expected
            )


@pytest.mark.parametrize("role", list(FxRole))
@pytest.mark.parametrize("amount", ["13.123456789", "-13.123456789"])
def test_one_rounding_toward_the_role_is_independent_of_decimal_context(
    role: FxRole, amount: str
) -> None:
    observed = quote("1.03")
    down = role in {FxRole.EQUITY, FxRole.REFERENCE, FxRole.FLOW}
    exact = Fraction(amount) * (Fraction(100, 103) if down else 1)
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        converted = to_aggregate_unit(
            Decimal(amount), SettlementAsset.USD, role, observed, None, 0, LIMITS
        )
    result = Fraction(converted)
    quantum = Fraction(1, 100_000_000)
    assert result <= exact < result + quantum if down else result - quantum < exact <= result
    assert (result / quantum).denominator == 1


def test_without_usd_every_legacy_amount_is_returned_byte_identically() -> None:
    for asset in (SettlementAsset.USDT, SettlementAsset.USDC):
        for role in FxRole:
            amount = Decimal("123.450000000000")
            result = to_aggregate_unit(amount, asset, role, None, Decimal("0.95"), 999_999, LIMITS)
            assert result is amount
            assert result.as_tuple() == amount.as_tuple()


def test_flow_and_reference_have_the_equity_factor_not_the_loss_factor() -> None:
    for observed in (quote("0.95"), quote("1.05"), None):
        args = (Decimal(100), SettlementAsset.USD)
        expected = to_aggregate_unit(*args, FxRole.EQUITY, observed, Decimal("0.95"), 0, LIMITS)
        assert (
            to_aggregate_unit(*args, FxRole.FLOW, observed, Decimal("0.95"), 0, LIMITS) == expected
        )
        assert (
            to_aggregate_unit(*args, FxRole.REFERENCE, observed, Decimal("0.95"), 0, LIMITS)
            == expected
        )


def test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary() -> None:
    clock = ManualClock(0)
    held, since = BasisState.OK, None

    def read(price: str | None, advance_s: int = 0) -> BasisState:
        nonlocal held, since
        clock.advance_ns(advance_s * 1_000_000_000)
        now = clock.now_utc_ns() // 1_000_000
        observed = None if price is None else quote(price, now)
        result = basis_state(observed, now, LIMITS, held, since)
        held, since = result.held, result.since_ms
        return result.state

    assert read("0.99") is BasisState.TWO_LEG_BLOCKED
    assert read("0.98") is BasisState.EXTREME
    assert read("1") is BasisState.EXTREME
    assert read("1", 3599) is BasisState.EXTREME
    assert read("0.99", 1) is BasisState.EXTREME  # exactly half resets the clear clock
    assert since is None
    assert read("1") is BasisState.EXTREME
    assert read(None, 3599) is BasisState.UNKNOWN
    assert held is BasisState.EXTREME
    assert since is None
    assert read("1") is BasisState.EXTREME
    assert read("1", 3600) is BasisState.TWO_LEG_BLOCKED
    assert read("1", 3599) is BasisState.TWO_LEG_BLOCKED
    assert read("0.995", 1) is BasisState.TWO_LEG_BLOCKED
    assert since is None
    assert read("1") is BasisState.TWO_LEG_BLOCKED
    assert read("1", 3600) is BasisState.OK


@pytest.mark.parametrize(
    ("state", "entry", "pair"),
    [
        (BasisState.OK, None, None),
        (BasisState.TWO_LEG_BLOCKED, None, RiskCode.SETTLEMENT_BASIS_TWO_LEG),
        (BasisState.EXTREME, RiskCode.SETTLEMENT_BASIS_EXTREME, RiskCode.SETTLEMENT_BASIS_TWO_LEG),
        (BasisState.UNKNOWN, RiskCode.SETTLEMENT_FX_UNKNOWN, RiskCode.SETTLEMENT_FX_UNKNOWN),
        (None, RiskCode.SETTLEMENT_FX_UNKNOWN, RiskCode.SETTLEMENT_FX_UNKNOWN),
    ],
)
def test_only_the_documented_entry_scopes_are_refused(
    state: BasisState | None,
    entry: RiskCode | None,
    pair: RiskCode | None,
) -> None:
    assert entry_code(state) is entry
    assert two_leg_code(state) is pair
