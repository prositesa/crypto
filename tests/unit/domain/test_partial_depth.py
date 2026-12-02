"""Partial top-20 originals are validated DATA, never diff-book continuity evidence."""

import dataclasses
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from trader_domain.market_models import PartialDepthSnapshot
from trader_domain.market_ports import PartialDepthEvent


def partial_snapshot() -> PartialDepthSnapshot:
    """Literal Binance Futures payload shape, with distinct event/transaction times."""
    return PartialDepthSnapshot(
        symbol="BTCUSDT",
        event_ms=1_571_889_248_277,
        tx_ms=1_571_889_248_276,
        first_id=390_497_796,
        last_id=390_497_878,
        prev_id=390_497_794,
        bids=((Decimal("7403.89"), Decimal("0.002")),),
        asks=((Decimal("7405.96"), Decimal("0.15")),),
    )


def test_snapshot_preserves_original_numbers_and_frozen_levels() -> None:
    row = partial_snapshot()
    assert (row.event_ms, row.tx_ms) == (1_571_889_248_277, 1_571_889_248_276)
    assert (row.first_id, row.last_id, row.prev_id) == (390_497_796, 390_497_878, 390_497_794)
    assert row.bids == ((Decimal("7403.89"), Decimal("0.002")),)
    assert row.asks == ((Decimal("7405.96"), Decimal("0.15")),)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cast("Any", row).last_id = 390497879


def test_snapshot_does_not_invent_a_diff_join_or_clock_relationship() -> None:
    row = replace(partial_snapshot(), first_id=20, last_id=20, prev_id=900, event_ms=1, tx_ms=2)
    assert (row.first_id, row.last_id, row.prev_id) == (20, 20, 900)
    assert (row.event_ms, row.tx_ms) == (1, 2)
    assert not hasattr(row, "continuous")
    assert not hasattr(row, "received_mono_ns")


def test_empty_and_zero_levels_remain_unjudged_original_data() -> None:
    empty = replace(partial_snapshot(), bids=(), asks=())
    assert empty.bids == ()
    assert empty.asks == ()
    zero = replace(partial_snapshot(), bids=((Decimal(0), Decimal(0)),))
    assert zero.bids == ((Decimal(0), Decimal(0)),)


@pytest.mark.parametrize("field", ["event_ms", "tx_ms", "first_id", "last_id", "prev_id"])
@pytest.mark.parametrize("value", [True, -1, 1.5, "12", 2**63])
def test_original_ids_and_times_are_plain_bounded_integers(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match="int"):
        replace(partial_snapshot(), **{field: value})


def test_snapshot_refuses_an_impossible_original_id_range() -> None:
    with pytest.raises(ValueError, match="first_id is greater than last_id"):
        replace(partial_snapshot(), first_id=390_497_879)


@pytest.mark.parametrize(
    "levels",
    [
        [(Decimal(1), Decimal(1))],
        ((Decimal(1),),),
        ((Decimal(1), Decimal(1), Decimal(1)),),
        ((1.5, Decimal(1)),),
        ((Decimal(1), True),),
        ((Decimal("NaN"), Decimal(1)),),
        ((Decimal(1), Decimal("Infinity")),),
        ((Decimal(-1), Decimal(1)),),
        ((Decimal(1), Decimal(-1)),),
    ],
)
def test_bad_levels_are_refused_without_silent_coercion(levels: Any) -> None:
    with pytest.raises(ValueError, match=r"tuple|pair|Decimal|negative"):
        replace(partial_snapshot(), bids=levels)


def test_depth20_protocol_count_is_not_an_unbounded_book() -> None:
    levels = tuple((Decimal(100 - index), Decimal(1)) for index in range(20))
    assert len(replace(partial_snapshot(), bids=levels).bids) == 20
    with pytest.raises(ValueError, match="depth20"):
        replace(partial_snapshot(), asks=(*levels, (Decimal(1), Decimal(1))))


def test_event_retains_snapshot_and_optional_original_metadata() -> None:
    row = partial_snapshot()
    event = PartialDepthEvent(
        stream="btcusdt@depth20@100ms", snapshot=row, pair="BTCUSDT", venue_tag=1
    )
    assert event.snapshot is row
    assert (event.pair, event.venue_tag) == ("BTCUSDT", 1)
    assert not hasattr(event, "delta")


@pytest.mark.parametrize(
    ("field", "value"), [("stream", ""), ("snapshot", None), ("venue_tag", True)]
)
def test_partial_event_uses_the_existing_structural_envelope_contract(
    field: str,
    value: Any,
) -> None:
    event = PartialDepthEvent(stream="btcusdt@depth20@500ms", snapshot=partial_snapshot())
    with pytest.raises(ValueError, match=r"stream|snapshot|venue_tag"):
        replace(event, **{field: value})
