"""BT1 source availability, cross-venue total ordering and strict native events."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from tests.unit.lab import FAMILY, KEY, make_candle, make_filters
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.manage_vocab import FundingModel
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    CandleData,
    FilterSnapshot,
    FundingSettled,
    FuturesStat,
    FuturesStatKind,
    LiquidationPrint,
    UniverseChange,
    event_order_key,
    ordered_events,
    parse_event,
)
from trader_domain.venues import InstrumentKey


def _event_values(*, seq: int = 0) -> dict[str, Any]:
    return {
        "exchange_ns": 10,
        "available_ns": 20,
        "key": KEY,
        "family": FAMILY,
        "epoch_id": "epoch-1",
        "source_ref": "synthetic fixture",
        "seq": seq,
    }


def _trade(*, seq: int = 0) -> AggTradePrint:
    return AggTradePrint(
        **_event_values(seq=seq),
        trade_id="trade-1",
        price=Decimal("100.01"),
        quantity=Decimal("0.1"),
        buyer_maker=True,
    )


def test_availability_goldens_for_every_planned_source() -> None:
    policy = AvailabilityPolicy(see_ns=150 * NS_PER_MS)
    assert policy.candle(59_999) == 60 * NS_PER_S + 150 * NS_PER_MS
    assert policy.funding(8 * NS_PER_S) == 8 * NS_PER_S
    assert policy.statistics(5 * NS_PER_S) == 905 * NS_PER_S
    assert policy.archive_metrics(7 * NS_PER_S) == 907 * NS_PER_S
    assert (
        policy.liquidation(exchange_ns=100, received_ns=200, clock_offset_ns=30)
        == 100 + 150 * NS_PER_MS
    )
    assert (
        AvailabilityPolicy(see_ns=10).liquidation(
            exchange_ns=100, received_ns=200, clock_offset_ns=30
        )
        == 170
    )
    assert (
        AvailabilityPolicy(see_ns=10).liquidation(
            exchange_ns=100, received_ns=200, clock_offset_ns=-30
        )
        == 230
    )
    assert policy.universe(4) == 4
    assert policy.filters(6) == 6


@pytest.mark.parametrize(
    "method", ["candle", "funding", "statistics", "archive_metrics", "universe", "filters"]
)
def test_source_time_rejects_bool_and_negative(method: str) -> None:
    policy = AvailabilityPolicy(see_ns=0)
    bad_bool = True
    with pytest.raises(ValueError, match="source time"):
        getattr(policy, method)(bad_bool)
    with pytest.raises(ValueError, match="source time"):
        getattr(policy, method)(-1)


def test_all_seven_event_variants_round_trip_canonical_bytes() -> None:
    candle = CandleData.from_candle(make_candle())
    values = _event_values()
    events = (
        BarClosed(
            **{**values, "exchange_ns": 59_999 * NS_PER_MS, "available_ns": 60 * NS_PER_S},
            candle=candle,
        ),
        _trade(),
        LiquidationPrint(**values, side=Side.SELL, price=Decimal(100), quantity=Decimal(1)),
        FuturesStat(**values, statistic=FuturesStatKind.OI, open_interest_qty=Decimal(2)),
        FundingSettled(
            **values,
            rate=Decimal("-0.0001"),
            interval_ns=NS_PER_S,
            funding_model=FundingModel.DISCRETE,
        ),
        UniverseChange(**values, listed=True),
        FilterSnapshot(**values, filters=make_filters()),
    )
    for event in events:
        assert type(event).from_bytes(event.canonical_bytes()) == event
        assert parse_event(event.canonical_bytes()) == event
    assert candle.as_candle() == make_candle()


@given(st.permutations(tuple(range(7))))
def test_total_order_is_independent_of_input_order_and_uses_source_sequence(
    order: list[int],
) -> None:
    events = tuple(_trade(seq=index) for index in order)
    ordered = ordered_events(events)
    assert tuple(event.seq for event in ordered) == tuple(range(7))
    assert tuple(event_order_key(event) for event in ordered) == tuple(
        sorted(event_order_key(event) for event in events)
    )


def test_cross_venue_same_symbol_tie_has_an_explicit_segment_and_duplicates_reject() -> None:
    first = _trade()
    foreign = AggTradePrint.model_validate(
        {**first.model_dump(), "key": InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")}
    )
    assert ordered_events((first, foreign)) == ordered_events((foreign, first))
    assert event_order_key(first) != event_order_key(foreign)
    with pytest.raises(ValueError, match="duplicate"):
        ordered_events((first, first))


@pytest.mark.parametrize(
    "changes",
    [
        {"available_ns": 9},
        {"seq": True},
        {"price": 100.01},
        {"quantity": 0},
        {"price": Decimal("1e31")},
        {"buyer_maker": "true"},
    ],
)
def test_malformed_or_float_native_prints_never_normalize(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        AggTradePrint.model_validate({**_trade().model_dump(), **changes})


def test_candle_validation_reuses_actual_candle_rules_and_refuses_forming_bars() -> None:
    with pytest.raises(ValidationError, match="closed"):
        CandleData.from_candle(replace(make_candle(), closed=False))
    with pytest.raises(ValidationError, match="prices"):
        CandleData.model_validate(
            {**CandleData.from_candle(make_candle()).model_dump(), "high": Decimal(99)}
        )


def test_statistics_keep_missing_unknown_instead_of_inventing_zero() -> None:
    with pytest.raises(ValidationError, match="observed fields"):
        FuturesStat(**_event_values(), statistic=FuturesStatKind.TAKER, taker_buy_qty=Decimal(1))
    basis = FuturesStat(
        **_event_values(), statistic=FuturesStatKind.BASIS, basis_rate=Decimal("-0.005")
    )
    assert basis.basis_rate == Decimal("-0.005")
    assert basis.open_interest_qty is None


def test_bar_and_filter_payloads_cannot_cross_the_actual_instrument() -> None:
    with pytest.raises(ValidationError, match="match"):
        BarClosed(
            **{
                **_event_values(),
                "key": InstrumentKey(ContractVenue.USD_M, "ETHUSDT"),
                "exchange_ns": 59_999 * NS_PER_MS,
                "available_ns": 60 * NS_PER_S,
            },
            candle=CandleData.from_candle(make_candle()),
        )
    with pytest.raises(ValidationError, match="actual instrument"):
        FilterSnapshot(
            **{**_event_values(), "key": InstrumentKey(ContractVenue.USD_M, "ETHUSDT")},
            filters=make_filters(),
        )


def test_union_reader_has_no_unknown_kind_success_fallback() -> None:
    data = _trade().canonical_bytes().replace(b'"AGG_TRADE"', b'"NEW_KIND"')
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        parse_event(data)


def test_different_event_kinds_have_explicit_rank_before_instrument_sequence() -> None:
    values = _event_values()
    events = (
        FilterSnapshot(**values, filters=make_filters()),
        UniverseChange(**values, listed=True),
        FundingSettled(
            **values, rate=Decimal(0), interval_ns=1, funding_model=FundingModel.DISCRETE
        ),
        FuturesStat(**values, statistic=FuturesStatKind.OI, open_interest_qty=Decimal(0)),
        LiquidationPrint(**values, side=Side.SELL, price=Decimal(1), quantity=Decimal(1)),
        _trade(),
    )
    ordered = ordered_events(events)
    assert tuple(event.kind for event in ordered) == (
        "AGG_TRADE",
        "LIQUIDATION",
        "FUTURES_STAT",
        "FUNDING_SETTLED",
        "UNIVERSE_CHANGE",
        "FILTER_SNAPSHOT",
    )
    assert tuple(event_order_key(event)[1] for event in ordered) == (1, 2, 3, 4, 5, 6)
