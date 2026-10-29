"""FN0 portal display contracts, with independent rational and boundary oracles."""

import ast
from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import PROJECT_ROOT
from trader_domain.contract_family import ContractVenue, QuantityUnit, quantity_unit_of
from trader_domain.portal_view import (
    DAY_MS,
    AgeState,
    AgeStatus,
    FormattedNumber,
    NetPnl,
    PnlDenomination,
    UnrealizedPnl,
    coin_value_usd,
    fmt_signed,
    margin_ratio,
    r_multiple,
    roe,
    trading_day_bounds,
    upnl,
    upnl_inverse,
    upnl_linear,
)

D = Decimal
SIGNED_DECIMALS = st.decimals(
    min_value="-1000000", max_value="1000000", places=6, allow_nan=False, allow_infinity=False
)
POSITIVE_DECIMALS = st.decimals(
    min_value="0.000001", max_value="1000000", places=6, allow_nan=False, allow_infinity=False
)


def test_linear_and_inverse_goldens_and_units() -> None:
    assert upnl_linear(D("2"), D("100"), D("125")) == D("50")
    assert upnl_linear(D("-2"), D("100"), D("125")) == D("-50")
    inverse = upnl_inverse(D("2"), D("100"), D("100"), D("125"))
    assert inverse == D("0.4")
    assert coin_value_usd(inverse, D("125")) == D("50")


@given(qty=SIGNED_DECIMALS, entry=POSITIVE_DECIMALS, mark=POSITIVE_DECIMALS)
def test_linear_matches_fraction_oracle(qty: Decimal, entry: Decimal, mark: Decimal) -> None:
    expected = Fraction(qty) * (Fraction(mark) - Fraction(entry))
    actual = upnl_linear(qty, entry, mark)
    assert Fraction(actual) == expected
    assert upnl_linear(-qty, entry, mark) == actual.copy_negate()
    assert (actual == 0) == (expected == 0)


@given(
    contracts=SIGNED_DECIMALS,
    contract_size=POSITIVE_DECIMALS,
    entry=POSITIVE_DECIMALS,
    mark=POSITIVE_DECIMALS,
)
def test_inverse_matches_fraction_sign_symmetry_and_rounding_bound(
    contracts: Decimal, contract_size: Decimal, entry: Decimal, mark: Decimal
) -> None:
    expected = (
        Fraction(contracts) * Fraction(contract_size) * (1 / Fraction(entry) - 1 / Fraction(mark))
    )
    actual = upnl_inverse(contracts, contract_size, entry, mark)
    error = abs(Fraction(actual) - expected)
    assert error <= max(Fraction(1), abs(expected)) / Fraction(10**70)
    assert upnl_inverse(-contracts, contract_size, entry, mark) == actual.copy_negate()
    assert (actual == 0) == (expected == 0)
    if expected:
        assert (actual > 0) == (expected > 0)


def test_okx_contract_value_golden_is_not_the_base_coin_formula() -> None:
    # BTC-USDT-SWAP: ctVal 0.01 BTC, ctMult 1 (contract_family, LIVE 2026-10-15).
    unit = quantity_unit_of(ContractVenue.OKX_SWAP)
    assert unit is QuantityUnit.CONTRACT_LINEAR
    long = upnl(unit, D("100"), D("60000"), D("61000"), contract_value=D("0.01"))
    short = upnl(unit, D("-100"), D("60000"), D("61000"), contract_value=D("0.01"))
    assert long == UnrealizedPnl(D("1000"), PnlDenomination.QUOTE)
    assert short == UnrealizedPnl(D("-1000"), PnlDenomination.QUOTE)
    # The base-coin kernel fed the native contract count is wrong by 1 / ctVal (100x).
    assert upnl_linear(D("100"), D("60000"), D("61000")) == D("100000")


def test_unit_aware_upnl_matches_each_segment_golden() -> None:
    usd_m = quantity_unit_of(ContractVenue.USD_M)
    coin_m = quantity_unit_of(ContractVenue.COIN_M)
    assert upnl(usd_m, D("2"), D("100"), D("125")) == UnrealizedPnl(D("50"), PnlDenomination.QUOTE)
    assert upnl(coin_m, D("2"), D("100"), D("125"), contract_size=D("100")) == UnrealizedPnl(
        D("0.4"), PnlDenomination.COIN
    )
    for segment in (ContractVenue.BYBIT_LINEAR, ContractVenue.KRAKEN_PF):
        result = upnl(quantity_unit_of(segment), D("-3"), D("10"), D("8"))
        assert result == UnrealizedPnl(D("6"), PnlDenomination.QUOTE)


@pytest.mark.parametrize(
    ("unit", "sizes", "message"),
    [
        (QuantityUnit.CONTRACT_LINEAR, {}, "requires contract_value"),
        (QuantityUnit.CONTRACT_INVERSE, {}, "requires contract_size"),
        (QuantityUnit.BASE, {"contract_value": D("0.01")}, "takes no contract_value"),
        (QuantityUnit.BASE, {"contract_size": D("100")}, "takes no contract_size"),
        (
            QuantityUnit.CONTRACT_LINEAR,
            {"contract_value": D("0.01"), "contract_size": D("100")},
            "takes no contract_size",
        ),
        (
            QuantityUnit.CONTRACT_INVERSE,
            {"contract_size": D("100"), "contract_value": D("0.01")},
            "takes no contract_value",
        ),
        (QuantityUnit.CONTRACT_LINEAR, {"contract_value": D(0)}, "above zero"),
        (QuantityUnit.CONTRACT_LINEAR, {"contract_value": D("-0.01")}, "above zero"),
        (QuantityUnit.CONTRACT_LINEAR, {"contract_value": D("NaN")}, "native finite Decimal"),
        (QuantityUnit.CONTRACT_INVERSE, {"contract_size": D(0)}, "above zero"),
    ],
)
def test_unit_aware_upnl_refuses_a_missing_stray_or_invalid_size(
    unit: QuantityUnit, sizes: dict[str, Decimal], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        upnl(unit, D("1"), D("100"), D("125"), **sizes)


@pytest.mark.parametrize("bad", ["BASE", None, ContractVenue.USD_M, 0])
def test_unit_aware_upnl_refuses_an_unknown_unit(bad: object) -> None:
    with pytest.raises(TypeError, match="native QuantityUnit"):
        upnl(cast("Any", bad), D("1"), D("100"), D("125"))


def test_unit_aware_upnl_covers_every_quantity_unit() -> None:
    sizes: dict[QuantityUnit, dict[str, Decimal]] = {
        QuantityUnit.BASE: {},
        QuantityUnit.CONTRACT_LINEAR: {"contract_value": D("0.01")},
        QuantityUnit.CONTRACT_INVERSE: {"contract_size": D("100")},
    }
    assert set(sizes) == set(QuantityUnit)
    for unit, size in sizes.items():
        assert upnl(unit, D("1"), D("100"), D("100"), **size).amount == 0


@given(
    contracts=SIGNED_DECIMALS,
    contract_value=POSITIVE_DECIMALS,
    entry=POSITIVE_DECIMALS,
    mark=POSITIVE_DECIMALS,
)
def test_contract_linear_matches_fraction_oracle(
    contracts: Decimal, contract_value: Decimal, entry: Decimal, mark: Decimal
) -> None:
    expected = Fraction(contracts) * Fraction(contract_value) * (Fraction(mark) - Fraction(entry))
    actual = upnl(
        QuantityUnit.CONTRACT_LINEAR, contracts, entry, mark, contract_value=contract_value
    )
    assert actual.denomination is PnlDenomination.QUOTE
    assert Fraction(actual.amount) == expected


def test_unrealized_pnl_requires_native_amount_and_denomination() -> None:
    with pytest.raises(ValueError, match="native finite Decimal"):
        UnrealizedPnl(cast("Any", 1.0), PnlDenomination.QUOTE)
    with pytest.raises(TypeError, match="native PnlDenomination"):
        UnrealizedPnl(D("1"), cast("Any", "QUOTE"))


def test_zero_at_entry_and_zero_size() -> None:
    assert upnl_linear(D("2"), D("100"), D("100")) == 0
    assert upnl_inverse(D("2"), D("100"), D("100"), D("100")) == 0
    assert upnl_linear(D(0), D("100"), D("125")) == 0
    assert upnl_inverse(D(0), D("100"), D("100"), D("125")) == 0


def test_roe_margin_ratio_and_r_multiple_goldens() -> None:
    assert roe(D("5"), D("20")) == D("0.25")
    assert margin_ratio(D("2"), D("100")) == D("0.02")
    assert r_multiple(D("-10"), D("4")) == D("-2.5")


@pytest.mark.parametrize(
    ("function", "arguments"),
    [
        (roe, (D("1"), D(0))),
        (margin_ratio, (D("1"), D(0))),
        (margin_ratio, (D("-1"), D("10"))),
        (r_multiple, (D("1"), D(0))),
        (upnl_linear, (D("1"), D(0), D("100"))),
        (upnl_linear, (D("1"), D("100"), D(0))),
        (upnl_linear, (D("1"), D("100"), D("-1"))),
        (upnl_inverse, (D("1"), D(0), D("100"), D("100"))),
        (upnl_inverse, (D("1"), D("1"), D(0), D("100"))),
        (upnl_inverse, (D("1"), D("1"), D("-1"), D("100"))),
        (upnl_inverse, (D("1"), D("1"), D("100"), D(0))),
        (upnl_inverse, (D("1"), D("1"), D("100"), D("-1"))),
        (coin_value_usd, (D("1"), D(0))),
    ],
)
def test_invalid_financial_domains_are_refused(function: Any, arguments: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError, match=r"above zero|must not be negative"):
        function(*arguments)


@pytest.mark.parametrize(
    "bad",
    [1, 1.0, True, None, "1", D("NaN"), D("Infinity"), D("-Infinity")],
)
def test_binary_or_non_finite_money_is_refused(bad: object) -> None:
    value = cast("Any", bad)
    with pytest.raises(ValueError, match="native finite Decimal"):
        upnl_linear(value, D("100"), D("125"))


def test_net_pnl_separates_costs_and_signed_funding() -> None:
    paid = NetPnl(gross=D("100"), commission=D("2"), funding=D("-3"), slippage=D("1"))
    received = NetPnl(gross=D("100"), commission=D("2"), funding=D("3"), slippage=D("1"))
    assert paid.net == D("94")
    assert received.net == D("100")
    attribute = "gross"
    with pytest.raises(FrozenInstanceError):
        setattr(paid, attribute, D(0))


@pytest.mark.parametrize("field", ["commission", "slippage"])
def test_net_pnl_refuses_negative_costs(field: str) -> None:
    values = {"gross": D("1"), "commission": D(0), "funding": D(0), "slippage": D(0)}
    values[field] = D("-0.01")
    with pytest.raises(ValueError, match="must not be negative"):
        NetPnl(**cast("Any", values))


@pytest.mark.parametrize("field", ["gross", "commission", "funding", "slippage"])
@pytest.mark.parametrize("bad", [1.0, 1, D("NaN"), D("Infinity")])
def test_net_pnl_refuses_non_native_values(field: str, bad: object) -> None:
    values: dict[str, object] = {
        "gross": D("1"),
        "commission": D(0),
        "funding": D(0),
        "slippage": D(0),
    }
    values[field] = bad
    with pytest.raises(ValueError, match="native finite Decimal"):
        NetPnl(**cast("Any", values))


def test_zero_costs_and_zero_maintenance_margin_are_valid() -> None:
    assert NetPnl(gross=D("1"), commission=D(0), funding=D(0), slippage=D(0)).net == D("1")
    assert margin_ratio(D(0), D("10")) == 0


def test_non_terminating_result_has_80_significant_digits_rounded_half_even() -> None:
    # 1 * 1 * (1/1 - 1/3) = 2/3: 79 sixes, then the 80th digit rounded up to 7.
    assert upnl_inverse(D("1"), D("1"), D("1"), D("3")) == D("0." + "6" * 79 + "7")
    # 1/3 rounds down at the 80th digit.
    assert roe(D("1"), D("3")) == D("0." + "3" * 80)


def test_trading_day_is_half_open_on_utc_milliseconds() -> None:
    assert trading_day_bounds(DAY_MS - 1) == (0, DAY_MS)
    assert trading_day_bounds(DAY_MS) == (DAY_MS, 2 * DAY_MS)
    start, end = trading_day_bounds(1_700_000_000_000)
    assert start == (1_700_000_000_000 // DAY_MS) * DAY_MS
    assert end - start == DAY_MS
    assert start <= 1_700_000_000_000 < end


@pytest.mark.parametrize("bad", [-1, 1.0, True, "1", None])
def test_trading_day_refuses_invalid_timestamps(bad: object) -> None:
    with pytest.raises(ValueError, match="native integer"):
        trading_day_bounds(cast("Any", bad))


def test_age_boundaries_and_future_data_are_not_current() -> None:
    fresh = AgeState.of(1_000, 1_999, 1_000)
    stale = AgeState.of(1_000, 2_000, 1_000)
    future = AgeState.of(1_000, 999, 1_000)
    assert (fresh.age_ms, fresh.status, fresh.is_current) == (999, AgeStatus.FRESH, True)
    assert (stale.age_ms, stale.status, stale.is_current) == (1_000, AgeStatus.STALE, False)
    assert (future.age_ms, future.status, future.is_current) == (-1, AgeStatus.FUTURE, False)


def test_zero_age_is_fresh_and_current() -> None:
    state = AgeState.of(1_000, 1_000, 1_000)
    assert (state.age_ms, state.status, state.is_current) == (0, AgeStatus.FRESH, True)


def test_age_record_cannot_claim_a_contradictory_status() -> None:
    with pytest.raises(ValueError, match="status does not follow"):
        AgeState(as_of_ms=1_000, age_ms=-1, stale_ms=1_000, status=AgeStatus.FRESH)


@pytest.mark.parametrize("bad", [0, -1, 1.0, True, None])
def test_age_refuses_invalid_stale_threshold(bad: object) -> None:
    with pytest.raises(ValueError, match="native integer"):
        AgeState.of(1_000, 1_001, cast("Any", bad))


@pytest.mark.parametrize(
    ("value", "places", "expected"),
    [
        ("12.345", 2, "+12.34"),
        ("-12.345", 2, "-12.34"),
        ("0", 2, "0.00"),
        ("-0", 2, "0.00"),
        ("-0.001", 2, "0.00"),
        ("1.25", 1, "+1.2"),
        ("1.35", 1, "+1.4"),
        ("2", 0, "+2"),
        ("0.0001", 3, "0.000"),
    ],
)
def test_fmt_signed_fixed_point_and_half_even(value: str, places: int, expected: str) -> None:
    formatted = fmt_signed(D(value), places)
    assert formatted == FormattedNumber(text=expected, isolate=True)


@pytest.mark.parametrize("bad", [-1, 1.0, True, "2", None])
def test_fmt_signed_refuses_invalid_places(bad: object) -> None:
    with pytest.raises(ValueError, match="native integer"):
        fmt_signed(D("1"), cast("Any", bad))


def test_fmt_signed_widens_precision_for_long_values() -> None:
    assert fmt_signed(D("1E+100"), 2).text == "+1" + "0" * 100 + ".00"


@pytest.mark.parametrize("text", ["\u0661", "1\n", "\x00", "1\t", ""])
def test_formatted_number_requires_printable_ascii(text: str) -> None:
    with pytest.raises(ValueError, match="printable ASCII"):
        FormattedNumber(text=text)


def test_formatted_number_requires_isolation() -> None:
    not_isolated: Any = False
    with pytest.raises(ValueError, match="isolate must remain True"):
        FormattedNumber(text="1", isolate=not_isolated)


def test_module_is_l0_without_io_clock_or_float() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "portal_view.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module
            imported.add(node.module)
    # Standard library, plus the L0 unit vocabulary of the venues (no I/O, no clock).
    assert imported <= {
        "dataclasses",
        "decimal",
        "enum",
        "fractions",
        "typing",
        "trader_domain.contract_family",
    }
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"open", "float", "eval", "exec", "__import__"}
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.Constant) and isinstance(node.value, float) for node in ast.walk(tree)
    )
