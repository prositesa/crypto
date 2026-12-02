"""Edges of the order book that the chunk A review found untested (hand-off H2-F4, task T12).

Two mutants of the T4 tests survived: the view of a COMPLETE side asked for exactly as many levels
as it holds reported itself as cut off, and the largest update id (2**63 - 1) was only checked on
the accepted side.
"""

from decimal import Decimal

import pytest

from tests.unit.domain.order_book_support import (
    BASE_ASKS,
    BASE_BIDS,
    base_snapshot,
    make_delta,
    seeded_book,
)
from trader_domain.order_book import MAX_UPDATE_ID, DepthDelta, DepthSnapshot


def test_a_view_of_exactly_the_levels_a_complete_side_holds_is_complete() -> None:
    book = seeded_book(100, requested_limit=1000)  # four levels a side, the whole of both
    view = book.view(len(BASE_BIDS))
    assert view is not None
    assert len(view.bids) == len(BASE_BIDS)
    assert view.complete_bid
    assert view.complete_ask
    assert view.bid_frontier is None
    assert view.ask_frontier is None
    assert len(BASE_ASKS) == len(BASE_BIDS)


def test_a_view_of_fewer_levels_than_a_side_holds_is_cut_off_at_its_last_level() -> None:
    book = seeded_book(100, requested_limit=1000)
    view = book.view(len(BASE_BIDS) - 1)
    assert view is not None
    assert not view.complete_bid
    assert view.bid_frontier == Decimal(98)


def test_the_largest_update_id_is_accepted_and_the_next_one_is_refused() -> None:
    make_delta(MAX_UPDATE_ID - 10, MAX_UPDATE_ID, MAX_UPDATE_ID - 20)
    base_snapshot(MAX_UPDATE_ID)
    with pytest.raises(ValueError, match="last_id"):
        DepthDelta(
            symbol="TESTUSDT",
            first_id=MAX_UPDATE_ID,
            last_id=MAX_UPDATE_ID + 1,
            prev_id=1,
            event_ms=1,
            tx_ms=1,
            bids=(),
            asks=(),
        )
    with pytest.raises(ValueError, match="last_update_id"):
        DepthSnapshot(
            last_update_id=MAX_UPDATE_ID + 1,
            event_ms=1,
            tx_ms=1,
            bids=(),
            asks=(),
        )
    assert MAX_UPDATE_ID == 2**63 - 1
