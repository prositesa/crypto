"""P5 E15 price-only history, native identity and no-lookahead boundaries."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from typing import cast

import pytest

from trader_domain.contract_family import ContractVenue
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage


def bar() -> MarkPriceBar:
    return MarkPriceBar(
        open_time_ms=0,
        open=Decimal(100),
        high=Decimal(101),
        low=Decimal(99),
        close=Decimal(100),
        close_time_ms=59999,
    )


def page() -> MarkPriceKlinePage:
    return MarkPriceKlinePage(
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        interval="1m",
        bars=(bar(),),
        forming_dropped=False,
        requested_limit=499,
        end_ms=None,
        fetched_utc_ns=60000000000,
        exchange_now_ms=60000,
        uncertainty_ms=1,
    )


def test_native_mark_history_is_price_only_and_immutable() -> None:
    value = page()
    assert value.bars[0].close == Decimal(100)
    assert not hasattr(value.bars[0], "volume")
    assert not hasattr(value.bars[0], "trades")
    with pytest.raises(FrozenInstanceError):
        value.bars[0].close = Decimal(3)  # type: ignore[misc]


@pytest.mark.parametrize(
    "value",
    [
        0,
        1.0,
        True,
        Decimal(0),
        Decimal(-1),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("1e31"),
        Decimal("1." + "1" * 40),
    ],
)
def test_mark_price_requires_finite_positive_bounded_native_decimal(value: object) -> None:
    with pytest.raises(ValueError, match="mark price"):
        replace(bar(), close=cast("Decimal", value))


@pytest.mark.parametrize("value", [-1, True, 0.0, "0", 2**63])
def test_mark_time_cannot_be_boolean_float_text_negative_or_oversized(value: object) -> None:
    with pytest.raises(ValueError, match="int64"):
        replace(bar(), open_time_ms=cast("int", value))


def test_close_cut_includes_exact_boundary_and_refuses_one_millisecond_uncertain() -> None:
    assert page().bars == (bar(),)
    with pytest.raises(ValueError, match="not closed"):
        replace(page(), uncertainty_ms=2)


def test_mark_page_cannot_accept_unaligned_or_contract_shaped_history() -> None:
    with pytest.raises(ValueError, match="unaligned"):
        replace(page(), bars=(replace(bar(), open_time_ms=1),))
    with pytest.raises(ValueError, match="native mark"):
        replace(page(), bars=(cast("MarkPriceBar", object()),))
    with pytest.raises(ValueError, match="chronology"):
        replace(page(), bars=(bar(), bar()))


@pytest.mark.parametrize("value", [True, 0, 1501, "499"])
def test_mark_page_limit_uses_original_kline_policy(value: object) -> None:
    with pytest.raises(ValueError, match="limit"):
        replace(page(), requested_limit=cast("int", value))
