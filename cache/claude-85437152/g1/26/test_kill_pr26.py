"""Proposed killing tests for the surviving PR #26 mutants (review scratch, not committed)."""

from decimal import Decimal
from typing import Any

import pytest

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import ProtectionState, ProtectionView, RouterDownView
from trader_domain.portal_view import (
    AgeState,
    AgeStatus,
    FormattedNumber,
    NetPnl,
    fmt_signed,
    margin_ratio,
    upnl_inverse,
    upnl_linear,
)
from trader_domain.venues import InstrumentKey

D = Decimal
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


def test_k01_zero_costs_and_zero_maintenance_are_valid() -> None:
    assert NetPnl(gross=D("1"), commission=D(0), funding=D(0), slippage=D(0)).net == D("1")
    assert margin_ratio(D(0), D("10")) == 0


def test_k02_k03_non_terminating_result_is_80_digits_half_even() -> None:
    # 1 * 1 * (1/1 - 1/3) = 2/3; 80 significant digits, last digit rounded half-even up.
    assert upnl_inverse(D("1"), D("1"), D("1"), D("3")) == D("0." + "6" * 79 + "7")


@pytest.mark.parametrize("mark", [D(0), D("-1")])
def test_k04_linear_refuses_non_positive_mark(mark: Decimal) -> None:
    with pytest.raises(ValueError, match="above zero"):
        upnl_linear(D("1"), D("100"), mark)


def test_k06_funding_must_be_native_decimal() -> None:
    bad: Any = 1.0
    with pytest.raises(ValueError, match="native finite Decimal"):
        NetPnl(gross=D("1"), commission=D(0), funding=bad, slippage=D(0))


def test_k08_zero_age_is_fresh_and_current() -> None:
    state = AgeState.of(1_000, 1_000, 1_000)
    assert (state.age_ms, state.status, state.is_current) == (0, AgeStatus.FRESH, True)


@pytest.mark.parametrize("text", ["1\n", "\x00", ""])
def test_k10_formatted_number_refuses_control_and_empty(text: str) -> None:
    with pytest.raises(ValueError, match="printable ASCII"):
        FormattedNumber(text=text)


def test_k12_fmt_signed_long_value() -> None:
    assert fmt_signed(D("1E+100"), 2).text == "+1" + "0" * 100 + ".00"


def _verified(**overrides: Any) -> ProtectionView:
    fields: dict[str, Any] = {
        "stop_price": D("81518.60"),
        "verified_at_utc_ns": 42,
        "exchange_order_id": "stop-fixture-1",
    }
    fields.update(overrides)
    return ProtectionView(BTC, ProtectionState.VERIFIED, 40, "fixture-v1", **fields)


@pytest.mark.parametrize("field", ["stop_price", "verified_at_utc_ns", "exchange_order_id"])
def test_k13_k14_verified_requires_each_field_alone(field: str) -> None:
    with pytest.raises(ValueError, match="verified protection requires"):
        _verified(**{field: None})


@pytest.mark.parametrize(
    "extra",
    [
        {"stop_price": D("1")},
        {"take_profit_prices": (D("1"),)},
        {"verified_at_utc_ns": 1},
        {"exchange_order_id": "x"},
    ],
)
def test_k15_missing_cannot_claim_any_protective_order(extra: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="missing protection needs a reason"):
        ProtectionView(BTC, ProtectionState.MISSING, 40, "fixture-v1", reason="none", **extra)


def test_k16_last_verified_is_the_latest_of_several_rows() -> None:
    early = ProtectionView(
        ETH,
        ProtectionState.VERIFIED,
        40,
        "fixture-v1",
        stop_price=D("1"),
        verified_at_utc_ns=30,
        exchange_order_id="stop-eth",
    )
    rows = (_verified(), early)
    assert RouterDownView(rows, 40, "fixture-v1", 42).last_protect_verified_ns == 42
    with pytest.raises(ValueError, match="latest actual verification"):
        RouterDownView(rows, 40, "fixture-v1", 30)


def test_k17_plain_string_state_is_refused() -> None:
    state: Any = "VERIFIED"
    with pytest.raises(TypeError, match="native protection state"):
        ProtectionView(BTC, state, 40, "fixture-v1")


@pytest.mark.parametrize("price", [D(0), D("-1"), D("NaN")])
def test_k20_take_profit_prices_are_validated(price: Decimal) -> None:
    with pytest.raises(ValueError, match="positive finite Decimal"):
        ProtectionView(
            BTC, ProtectionState.PENDING, 40, "fixture-v1", take_profit_prices=(price,)
        )
