"""MV8 schema-capacity and adverse inclusive-boundary proofs, without financial relaxation."""

from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pytest
from pydantic import ValidationError

from tests.unit.adapters.okx.support import READ_UTC_NS, payload
from trader.adapters.okx.parse_market import parse_position_tiers
from trader.adapters.okx.parsing import ParseFailure
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_inputs import (
    MAX_BRACKET_TIERS,
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
)


def test_all_99_raw_tiers_survive_with_no_boundary_borrow_or_financial_value_change() -> None:
    body = payload("position_tiers_btc_isolated.json")
    result = parse_position_tiers(
        body,
        symbol="BTC-USDT-SWAP",
        inst_family="BTC-USDT",
        quantity_step=Decimal("0.01"),
        as_of_utc_ns=READ_UTC_NS,
    )
    table = result.table
    assert len(table.tiers) == len(result.raw_tiers) == len(body["data"]) == 99
    assert table.as_of_utc_ns == READ_UTC_NS
    assert table.source is BracketSource.VENUE_PUBLIC_READ
    for index, (raw, row, projected) in enumerate(
        zip(result.raw_tiers, body["data"], table.tiers, strict=True)
    ):
        assert (
            raw.minimum,
            raw.maximum,
            raw.initial_rate,
            raw.maintenance_rate,
            raw.maximum_leverage,
        ) == (
            Decimal(row["minSz"]),
            Decimal(row["maxSz"]),
            Decimal(row["imr"]),
            Decimal(row["mmr"]),
            Decimal(row["maxLever"]),
        )
        assert projected.cap == raw.maximum
        assert projected.maint_margin_ratio == raw.maintenance_rate
        assert Fraction(1, projected.max_leverage) >= Fraction(raw.initial_rate)
        assert Fraction(projected.max_leverage) <= Fraction(raw.maximum_leverage)
        if index:
            previous = result.raw_tiers[index - 1]
            assert raw.minimum == previous.maximum + result.quantity_step
            assert projected.floor == previous.maximum
            assert raw.initial_rate >= previous.initial_rate
            assert raw.maintenance_rate >= previous.maintenance_rate
            assert projected.max_leverage <= table.tiers[index - 1].max_leverage
            # At previous inclusive maximum native chooses NEXT, never the favourable previous tier.
            boundary = Fraction(previous.maximum)
            assert boundary * Fraction(projected.maint_margin_ratio) >= boundary * Fraction(
                previous.maintenance_rate
            )
            assert boundary / projected.max_leverage >= boundary * Fraction(previous.initial_rate)
            # At the venue's next minimum the same native tier remains adverse or equal.
            quantity = Fraction(raw.minimum)
            assert quantity * Fraction(projected.maint_margin_ratio) == quantity * Fraction(
                raw.maintenance_rate
            )
            assert quantity / projected.max_leverage >= quantity * Fraction(raw.initial_rate)


@pytest.mark.parametrize(("count", "accepted"), [(99, True), (128, True), (129, False)])
def test_schema_has_finite_128_tier_capacity_and_preserves_all_existing_values(
    count: int, accepted: bool
) -> None:
    assert MAX_BRACKET_TIERS == 128
    tiers = tuple(
        BracketTier(
            floor=Decimal(index),
            cap=Decimal(index + 1),
            maint_margin_ratio=Decimal("0.01"),
            cum=Decimal(0),
            max_leverage=2,
        )
        for index in range(count)
    )
    values: dict[str, Any] = {
        "symbol": "BTC-USDT-SWAP",
        "venue": ContractVenue.OKX_SWAP,
        "source": BracketSource.VENUE_PUBLIC_READ,
        "basis": BracketBasis.QUANTITY,
        "tiers": tiers,
        "as_of_utc_ns": READ_UTC_NS,
    }
    if accepted:
        table = BracketTable(**values)
        assert table.tiers == tiers
        assert len(table.tiers) == count
    else:
        with pytest.raises(ValidationError):
            BracketTable(**values)


@pytest.mark.parametrize(
    "step", [Decimal("0.001"), Decimal("0.1"), Decimal(0), Decimal("NaN"), 0.01]
)
def test_inclusive_projection_requires_actual_positive_decimal_lot_step(step: object) -> None:
    with pytest.raises(ParseFailure):
        parse_position_tiers(
            payload("position_tiers_btc_isolated.json"),
            symbol="BTC-USDT-SWAP",
            inst_family="BTC-USDT",
            quantity_step=cast("Decimal", step),
            as_of_utc_ns=READ_UTC_NS,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [("minSz", "1000.02"), ("maxLever", "101"), ("mmr", "0.003"), ("imr", "0.001")],
)
def test_gap_or_favourable_tier_borrow_invalidates_whole_table(field: str, value: str) -> None:
    body = payload("position_tiers_btc_isolated.json")
    body["data"][1][field] = value
    with pytest.raises(ParseFailure):
        parse_position_tiers(
            body,
            symbol="BTC-USDT-SWAP",
            inst_family="BTC-USDT",
            quantity_step=Decimal("0.01"),
            as_of_utc_ns=READ_UTC_NS,
        )
