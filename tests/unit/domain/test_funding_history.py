"""Factual history constructors: representation bounds confer no funding authority."""

from dataclasses import FrozenInstanceError, fields
from decimal import Decimal
from typing import Any

import pytest

from trader_domain.contract_family import ContractVenue
from trader_domain.funding_history import (
    FundingHistoryPage,
    FundingHistoryRequest,
    FundingHistoryRow,
)
from trader_domain.market_models import MAX_INT64


def request(**changes: Any) -> FundingHistoryRequest:
    """A normal explicit request with individually replaced offered inputs."""
    values: dict[str, Any] = {"venue": ContractVenue.COIN_M, "symbol": "BTCUSD_PERP", "limit": 3}
    values.update(changes)
    return FundingHistoryRequest(**values)


def row(**changes: Any) -> FundingHistoryRow:
    """A signed factual row without prediction, observation time or coverage."""
    values: dict[str, Any] = {
        "venue": ContractVenue.COIN_M,
        "symbol": "BTCUSD_PERP",
        "funding_time_ms": 0,
        "funding_rate": Decimal("-1.2500"),
    }
    values.update(changes)
    return FundingHistoryRow(**values)


@pytest.mark.parametrize("limit", [1, 1000])
@pytest.mark.parametrize("time", [0, MAX_INT64])
def test_explicit_count_and_inclusive_int64_boundaries(limit: int, time: int) -> None:
    value = request(limit=limit, start_ms=time, end_ms=time)
    page = FundingHistoryPage(request=value, rows=(row(funding_time_ms=time),))
    assert page.request is value
    assert page.rows[0].funding_time_ms == time


@pytest.mark.parametrize("value", [0, -1, 1001, True, False, 1.0, "1", None])
def test_limit_is_a_native_bounded_integer(value: object) -> None:
    with pytest.raises(ValueError, match=r"^funding history limit"):
        request(limit=value)


@pytest.mark.parametrize("field", ["start_ms", "end_ms"])
@pytest.mark.parametrize("value", [-1, MAX_INT64 + 1, True, False, 0.0, "0"])
def test_times_refuse_coercion_and_overflow(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=r"^funding history time"):
        request(**{field: value})


def test_none_and_zero_are_distinct_and_reversed_window_is_refused() -> None:
    assert request().start_ms is None
    assert request(start_ms=0).start_ms == 0
    with pytest.raises(ValueError, match="reversed"):
        request(start_ms=1, end_ms=0)


@pytest.mark.parametrize(
    "value",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        "coin_m",
        None,
        object(),
    ],
)
def test_only_the_explicit_native_coin_m_venue_is_accepted(value: object) -> None:
    with pytest.raises(ValueError, match="requires COIN-M"):
        request(venue=value)
    with pytest.raises(ValueError, match="requires COIN-M"):
        row(venue=value)


@pytest.mark.parametrize("symbol", ["", "btcUSD", "BTC USD", "BTC\nUSD", "A" * 65, 1, None])
def test_symbol_is_native_uppercase_bounded_printable_text(symbol: object) -> None:
    with pytest.raises(ValueError, match=r"^funding history symbol"):
        request(symbol=symbol)
    with pytest.raises(ValueError, match=r"^funding history symbol"):
        row(symbol=symbol)


@pytest.mark.parametrize("symbol", ["A" * 64, "币USD_PERP", "A-B_C"])
def test_original_non_ascii_symbol_domain_is_retained(symbol: str) -> None:
    assert request(symbol=symbol).symbol == symbol


@pytest.mark.parametrize("rate", ["-1.25", "1.25", "-0.0000", "0E-30", "1E30", "1E-30"])
def test_signed_decimal_is_preserved_without_financial_reduction(rate: str) -> None:
    value = Decimal(rate)
    actual = row(funding_rate=value)
    assert actual.funding_rate is value
    assert actual.funding_rate.as_tuple() == value.as_tuple()


def test_adjusted_exponent_is_used_instead_of_tuple_exponent() -> None:
    # Forty digits with tuple exponent -69 still has the permitted adjusted exponent -30.
    accepted = Decimal("1." + "0" * 39 + "E-30")
    assert accepted.as_tuple().exponent == -69
    assert accepted.adjusted() == -30
    assert row(funding_rate=accepted).funding_rate is accepted
    with pytest.raises(ValueError, match="representation bounds"):
        row(funding_rate=Decimal("1" * 41))


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity", "1E31", "1E-31"])
def test_nonfinite_and_out_of_representation_decimals_are_refused(value: str) -> None:
    with pytest.raises(ValueError, match=r"^funding history number"):
        row(funding_rate=Decimal(value))


@pytest.mark.parametrize("value", [1, True, 0.1, "0.1", None])
def test_domain_numbers_are_native_decimal_without_coercion(value: object) -> None:
    with pytest.raises(ValueError, match="native finite Decimal"):
        row(funding_rate=value)


@pytest.mark.parametrize("value", [Decimal(0), Decimal("-0.00"), Decimal("1E30"), None])
def test_optional_price_keeps_zero_scale_and_absence(value: Decimal | None) -> None:
    assert row(mark_price=value).mark_price is value


@pytest.mark.parametrize("value", [Decimal("-0.01"), Decimal("NaN"), "0", 0, True])
def test_present_price_is_native_finite_and_nonnegative(value: object) -> None:
    with pytest.raises(ValueError, match=r"^funding history number"):
        row(mark_price=value)


@pytest.mark.parametrize("value", [None, "", "Regular", "special", " UNKNOWN 币 ", "x" * 128])
def test_opaque_rate_type_retains_text_without_an_enum_verdict(value: str | None) -> None:
    assert row(rate_type=value).rate_type is value


@pytest.mark.parametrize("value", ["x" * 129, 0, True, b"Regular", object()])
def test_rate_type_has_a_native_representation_bound(value: object) -> None:
    with pytest.raises(ValueError, match="bounded native text"):
        row(rate_type=value)


def test_page_retains_arrival_order_and_conflicting_duplicates() -> None:
    first = row(funding_time_ms=2, rate_type="Regular")
    second = row(funding_time_ms=1, funding_rate=Decimal("1.25"), rate_type="Other")
    values = (first, second, first)
    page = FundingHistoryPage(request=request(), rows=values)
    assert page.rows is values
    assert page.rows == (first, second, first)
    assert page.rows[0] is page.rows[2]
    assert FundingHistoryPage(request=request(), rows=()).rows == ()


@pytest.mark.parametrize(
    "changed",
    [{"symbol": "ETHUSD_PERP"}, {"funding_time_ms": 0}, {"funding_time_ms": 3}],
)
def test_page_refuses_instrument_and_explicit_window_mismatch(changed: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"^funding history row"):
        FundingHistoryPage(request=request(start_ms=1, end_ms=2), rows=(row(**changed),))


def test_exact_shape_and_count_checks_precede_row_field_access() -> None:
    class Donor:
        def __getattribute__(self, name: str) -> Any:
            raise AssertionError("row donor accessed")

    donor = Donor()
    with pytest.raises(ValueError, match="exceeds requested limit"):
        FundingHistoryPage(request=request(limit=1), rows=(donor, donor))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="native rows"):
        FundingHistoryPage(request=request(), rows=(donor,))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="native request and tuple"):
        FundingHistoryPage(request=donor, rows=())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="native request and tuple"):
        FundingHistoryPage(request=request(), rows=[])  # type: ignore[arg-type]


def test_native_subclasses_are_refused_without_calling_their_protocols() -> None:
    called: list[str] = []

    class Text(str):
        __slots__ = ()

        def __len__(self) -> int:
            called.append("text")
            raise AssertionError

        def upper(self) -> str:
            called.append("upper")
            raise AssertionError

    class Integer(int):
        def __le__(self, other: object) -> bool:
            called.append("integer")
            raise AssertionError

    class Number(Decimal):
        def is_finite(self) -> bool:
            called.append("decimal")
            raise AssertionError

    class Rows(tuple[FundingHistoryRow, ...]):
        __slots__ = ()

        def __len__(self) -> int:
            called.append("tuple")
            raise AssertionError

    class Request(FundingHistoryRequest):
        pass

    class Row(FundingHistoryRow):
        pass

    for changes in (
        {"symbol": Text("BTCUSD_PERP")},
        {"limit": Integer(1)},
        {"start_ms": Integer(0)},
    ):
        with pytest.raises(ValueError, match="funding history"):
            request(**changes)
    for row_changes in ({"funding_rate": Number("1")}, {"rate_type": Text("Regular")}):
        with pytest.raises(ValueError, match="funding history"):
            row(**row_changes)
    with pytest.raises(ValueError, match="native request and tuple"):
        FundingHistoryPage(request=request(), rows=Rows())
    with pytest.raises(ValueError, match="native request and tuple"):
        FundingHistoryPage(
            request=Request(venue=ContractVenue.COIN_M, symbol="BTC", limit=1), rows=()
        )
    with pytest.raises(ValueError, match="native rows"):
        FundingHistoryPage(
            request=request(),
            rows=(
                Row(
                    venue=ContractVenue.COIN_M,
                    symbol="BTCUSD_PERP",
                    funding_time_ms=0,
                    funding_rate=Decimal(0),
                ),
            ),
        )
    assert called == []


def test_records_are_frozen_slotted_and_have_only_factual_fields() -> None:
    value = row()
    with pytest.raises(FrozenInstanceError):
        value.symbol = "OTHER"  # type: ignore[misc]
    assert not hasattr(value, "__dict__")
    assert [field.name for field in fields(FundingHistoryPage)] == ["request", "rows"]
    assert {field.name for field in fields(FundingHistoryRequest)} == {
        "venue",
        "symbol",
        "limit",
        "start_ms",
        "end_ms",
    }
    assert {field.name for field in fields(FundingHistoryRow)} == {
        "venue",
        "symbol",
        "funding_time_ms",
        "funding_rate",
        "mark_price",
        "rate_type",
    }
