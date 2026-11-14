"""Detached USD-M facts preserve wire precision and never grant native authority."""

from dataclasses import fields, replace
from decimal import Decimal
from types import FunctionType
from typing import Any

import pytest

from trader_domain import usdm_funding_history as history
from trader_domain import venues
from trader_domain.contract_family import ContractVenue
from trader_domain.usdm_funding_history import (
    UsdFundingHistoryObservation,
    UsdFundingHistoryPage,
    UsdFundingHistoryRequest,
    UsdFundingHistoryRow,
)


def row(**changes: Any) -> UsdFundingHistoryRow:
    values: dict[str, Any] = {
        "venue": ContractVenue.USD_M,
        "symbol": "BTCUSDT",
        "funding_time_ms": 10,
        "funding_rate": Decimal("-0.00000"),
        "mark_price": Decimal("103.1200"),
        "rate_type": "future-opaque-type",
    }
    return UsdFundingHistoryRow(**(values | changes))


def test_page_preserves_duplicate_order_signed_zero_and_opaque_type() -> None:
    query = UsdFundingHistoryRequest(
        venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=3, start_ms=0, end_ms=20
    )
    older, newer = row(), row(funding_time_ms=20, funding_rate=Decimal("-1.2500"))
    page = UsdFundingHistoryPage(request=query, rows=(newer, older, older))
    assert page.rows == (newer, older, older)
    assert page.rows[1] is page.rows[2]
    assert older.funding_rate.as_tuple() == Decimal("-0.00000").as_tuple()
    assert older.mark_price is not None
    assert older.mark_price.as_tuple() == Decimal("103.1200").as_tuple()
    observed = UsdFundingHistoryObservation(
        page=page, body_available_mono_ns=0, page_accepted_mono_ns=1, body_sha256="a" * 64
    )
    assert repr(observed) == "UsdFundingHistoryObservation()"
    assert {field.name for field in fields(observed)} == {
        "page",
        "body_available_mono_ns",
        "page_accepted_mono_ns",
        "body_sha256",
    }


@pytest.mark.parametrize(
    "change",
    [
        {"venue": ContractVenue.COIN_M},
        {"symbol": "btcusdt"},
        {"symbol": "BTC USDT"},
        {"limit": True},
        {"limit": 0},
        {"limit": 1001},
        {"start_ms": -1},
        {"start_ms": 2, "end_ms": 1},
        {"end_ms": True},
    ],
)
def test_request_refuses_foreign_segment_bad_window_and_non_native_scalars(
    change: dict[str, Any],
) -> None:
    values: dict[str, Any] = {"venue": ContractVenue.USD_M, "symbol": "BTCUSDT", "limit": 2}
    values.update(change)
    with pytest.raises(ValueError, match=r"USD-M funding|funding history time"):
        UsdFundingHistoryRequest(**values)


@pytest.mark.parametrize(
    "change",
    [
        {"funding_rate": 0.1},
        {"funding_rate": Decimal("NaN")},
        {"funding_time_ms": True},
        {"mark_price": Decimal(-1)},
        {"rate_type": 7},
    ],
)
def test_known_row_fields_never_coerce_unknown_values(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"USD-M funding|funding history"):
        row(**change)


def test_inclusive_window_and_complete_page_refuse_instrument_or_count_mismatch() -> None:
    query = UsdFundingHistoryRequest(
        venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=2, start_ms=10, end_ms=20
    )
    boundary = UsdFundingHistoryPage(request=query, rows=(row(), row(funding_time_ms=20)))
    assert tuple(item.funding_time_ms for item in boundary.rows) == (10, 20)
    for rows in ((row(funding_time_ms=9),), (row(symbol="ETHUSDT"),), (row(),) * 3):
        with pytest.raises(ValueError, match="USD-M funding"):
            UsdFundingHistoryPage(request=query, rows=rows)
    value = UsdFundingHistoryObservation(
        page=UsdFundingHistoryPage(request=query, rows=()),
        body_available_mono_ns=1,
        page_accepted_mono_ns=2,
        body_sha256="0" * 64,
    )
    for change in (
        {"page_accepted_mono_ns": 0},
        {"body_available_mono_ns": True},
        {"body_sha256": "A" * 64},
        {"body_sha256": "0" * 63},
    ):
        with pytest.raises(ValueError, match=r"USD-M funding|funding history"):
            replace(value, **change)


def _segment_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("the segment code donor executed")


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.COIN_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_usdm_history_guard_refuses_every_other_segment_with_original_error(
    segment: ContractVenue,
) -> None:
    with pytest.raises(ValueError, match=r"^USD-M funding history requires its exact segment$"):
        UsdFundingHistoryRequest(venue=segment, symbol="BTCUSDT", limit=2)


@pytest.mark.parametrize("fault", ["getter_alias", "getter_code", "guard_alias", "guard_code"])
def test_usdm_history_authenticates_defining_supplier_before_getter_or_guard(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the USD-M history supplier donor executed")

    owner = history if fault.startswith("getter") else venues
    name = "_native_segment_operations" if fault.startswith("getter") else "require_binance_segment"
    original = getattr(owner, name)
    assert isinstance(original, FunctionType)
    with monkeypatch.context() as mutation:
        if fault.endswith("alias"):
            mutation.setattr(owner, name, donated)
        else:
            mutation.setattr(
                original,
                "__code__",
                _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars),
            )
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            UsdFundingHistoryRequest(venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=2)
        assert hits == []
    assert (
        UsdFundingHistoryRequest(venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=2).venue
        is ContractVenue.USD_M
    )


def test_usdm_history_retains_original_type_error_before_symbol_interpretation() -> None:
    class ForeignSymbol:
        def __str__(self) -> str:
            raise AssertionError("foreign symbol conversion executed")

    invalid: dict[str, Any] = {"venue": "USD_M", "symbol": ForeignSymbol(), "limit": 2}
    with pytest.raises(ValueError, match=r"^USD-M funding history requires its exact segment$"):
        UsdFundingHistoryRequest(**invalid)
