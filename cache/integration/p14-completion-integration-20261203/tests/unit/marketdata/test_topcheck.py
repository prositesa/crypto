"""The top cross-check (task T12): late-binding, no false positive, two mismatches in a row.

A depth event ending at ``u_e`` is recorded with the top of the book; it is compared with the last
``bookTicker`` row with ``u <= u_e`` only when a row with ``u > u_e`` has arrived. The cases below
are the ones the plan names: a ticker that arrives after the depth event must not cause a false
mismatch, a modified quantity is caught within two events, the grace expires an unchecked event
without failing, and a streak needs mismatches in a row.
"""

from decimal import Decimal
from typing import Final

import pytest

from tests.unit.domain.market_support import book_top
from tests.unit.marketdata.support import MS, S
from trader.marketdata.topcheck import (
    HISTORY_FACTOR,
    MAX_PENDING,
    MAX_TICKERS,
    CheckResult,
    TopCrossCheck,
)
from trader_domain.market_models import BookTop
from trader_domain.order_book import BookTopView

GRACE: Final = 2 * S


def view(
    update_id: int = 100,
    bid: str = "100",
    bid_qty: str = "5",
    ask: str = "101",
    ask_qty: str = "4",
) -> BookTopView:
    return BookTopView(
        bid=Decimal(bid),
        bid_quantity=Decimal(bid_qty),
        ask=Decimal(ask),
        ask_quantity=Decimal(ask_qty),
        last_update_id=update_id,
        version=1,
    )


def ticker(
    update_id: int, bid: str = "100", bid_qty: str = "5", ask: str = "101", ask_qty: str = "4"
) -> BookTop:
    return book_top(
        update_id=update_id,
        bid=Decimal(bid),
        bid_qty=Decimal(bid_qty),
        ask=Decimal(ask),
        ask_qty=Decimal(ask_qty),
    )


def make(grace: int = GRACE) -> TopCrossCheck:
    return TopCrossCheck(grace)


# --- the late binding ---------------------------------------------------------------------------


def test_an_event_is_compared_only_when_a_later_ticker_has_arrived() -> None:
    check = make()
    assert check.record_ticker(ticker(95), 0) == ()
    assert check.record_book(100, view(), 1 * MS) == ()  # nothing newer than 100 yet
    assert check.pending == 1
    results = check.record_ticker(ticker(101), 2 * MS)
    assert results == (CheckResult.MATCH,)
    assert check.pending == 0
    assert check.counters.matched == 1


def test_a_ticker_that_arrives_after_the_depth_event_causes_no_false_mismatch() -> None:
    """Depth is batched and the ticker is real time: the covering row is the LAST one with u <= u_e.

    The top moved at id 103 (a row with u=103 and a different bid) AFTER the depth event ending at
    100: the event must be compared with the row of id 95, not with the newest row.
    """
    check = make()
    check.record_ticker(ticker(95, bid="100"), 0)
    check.record_book(100, view(bid="100"), 1 * MS)
    results = check.record_ticker(ticker(103, bid="99"), 2 * MS)
    assert results == (CheckResult.MATCH,)
    assert check.streak == 0


def test_comparing_with_the_newest_row_without_aligning_ids_would_have_failed() -> None:
    """The wrong way (latest ticker against latest book) disagrees here; the right one does not."""
    check = make()
    check.record_ticker(ticker(95, bid="100"), 0)
    check.record_ticker(ticker(103, bid="99"), 1 * MS)
    results = check.record_book(100, view(bid="100"), 2 * MS)  # the ticker is already ahead
    assert results == (CheckResult.MATCH,)


def test_a_modified_quantity_is_a_mismatch_and_two_in_a_row_make_the_streak() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    check.record_book(100, view(bid_qty="6"), 1 * MS)  # the book has a quantity the stream lacks
    first = check.record_ticker(ticker(101), 2 * MS)
    assert first == (CheckResult.MISMATCH,)
    assert check.streak == 1
    check.record_book(110, view(bid_qty="6"), 3 * MS)
    second = check.record_ticker(ticker(111), 4 * MS)
    assert second == (CheckResult.MISMATCH,)
    assert check.streak == 2
    assert check.counters.max_streak == 2


@pytest.mark.parametrize(
    "field_value",
    [
        {"bid": "100.5"},
        {"bid_qty": "6"},
        {"ask": "102"},
        {"ask_qty": "3"},
    ],
    ids=["bid", "bid_qty", "ask", "ask_qty"],
)
def test_each_of_the_four_numbers_is_compared(field_value: dict[str, str]) -> None:
    check = make()
    check.record_ticker(ticker(90, **field_value), 0)
    check.record_book(100, view(), 1 * MS)
    assert check.record_ticker(ticker(101), 2 * MS) == (CheckResult.MISMATCH,)


def test_a_match_resets_the_streak() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    check.record_book(100, view(bid_qty="6"), 1 * MS)
    check.record_ticker(ticker(101), 2 * MS)
    assert check.streak == 1
    check.record_book(110, view(), 3 * MS)
    assert check.record_ticker(ticker(111), 4 * MS) == (CheckResult.MATCH,)
    assert check.streak == 0
    assert check.last_match_mono_ns == 4 * MS


def test_a_numerically_equal_decimal_is_a_match() -> None:
    check = make()
    check.record_ticker(ticker(90, bid="100.00", bid_qty="5.000"), 0)
    check.record_book(100, view(bid="100", bid_qty="5"), 1 * MS)
    assert check.record_ticker(ticker(101), 2 * MS) == (CheckResult.MATCH,)


def test_one_ticker_settles_every_event_below_its_id() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    for update_id in (100, 110, 120):
        check.record_book(update_id, view(), update_id * MS)
    results = check.record_ticker(ticker(115), 200 * MS)
    assert results == (CheckResult.MATCH, CheckResult.MATCH)  # 100 and 110; 120 waits
    assert check.pending == 1


def test_the_default_ticker_history_holds_a_burst_of_thousands_of_rows() -> None:
    """Review B-07 (T12-17): LIVE showed 3,834 BTCUSDT rows in one second; a short history would
    evict the covering ticker and silently verify nothing."""
    assert MAX_TICKERS == 4096
    check = make()
    for update_id in range(1, 101):
        assert check.record_ticker(ticker(update_id), 0) == ()
    # the depth event ends at 60: its covering ticker (u = 60) must still be there
    assert check.record_book(60, view(update_id=60), 0) == (CheckResult.MATCH,)
    assert check.counters.uncovered == 0


def test_the_ticker_history_is_exactly_the_bound_deep() -> None:
    check = make()
    for update_id in range(1, MAX_TICKERS + 1):
        check.record_ticker(ticker(update_id), 0)
    # the oldest row is still the covering one of an event that ends at its id (a newer row exists)
    assert check.record_book(1, view(update_id=1), 0) == (CheckResult.MATCH,)
    check = make()
    for update_id in range(1, MAX_TICKERS + 2):
        check.record_ticker(ticker(update_id), 0)
    assert check.record_book(1, view(update_id=1), 0) == (CheckResult.UNCOVERED,)  # row 1 is gone


# --- no verdict without evidence ----------------------------------------------------------------


def test_an_event_without_an_earlier_ticker_is_uncovered_not_a_failure() -> None:
    check = make()
    check.record_book(100, view(), 1 * MS)
    results = check.record_ticker(ticker(105), 2 * MS)  # the only row is newer than the event
    assert results == (CheckResult.UNCOVERED,)
    assert check.streak == 0
    assert check.counters.uncovered == 1


def test_an_event_that_waits_longer_than_the_grace_expires_without_failing() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    check.record_book(100, view(bid_qty="6"), 1 * S)
    assert check.expire(1 * S + GRACE) == 0  # at the limit it still waits
    assert check.expire(1 * S + GRACE + 1) == 1  # one nanosecond later it is gone
    assert check.streak == 0
    assert check.counters.expired == 1
    assert check.record_ticker(ticker(101), 4 * S) == ()  # nothing left to compare


def test_recording_an_event_also_expires_the_old_ones() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    check.record_book(100, view(), 1 * S)
    check.record_book(110, view(), 1 * S + GRACE + 1)
    assert check.pending == 1
    assert check.counters.expired == 1


def test_the_pending_list_is_bounded_and_counts_what_it_drops() -> None:
    check = TopCrossCheck(GRACE, max_pending=3)
    for index in range(5):
        check.record_book(100 + index, view(), 1 * MS)
    assert check.pending == 3
    assert check.counters.overflowed == 2
    assert MAX_PENDING >= 64


def test_ids_that_do_not_grow_are_counted_and_ignored() -> None:
    check = make()
    check.record_ticker(ticker(90), 0)
    assert check.record_ticker(ticker(90), 1 * MS) == ()  # a duplicate row
    assert check.record_ticker(ticker(80), 2 * MS) == ()  # a reordered row
    assert check.counters.ticker_regressions == 2
    check.record_book(100, view(), 3 * MS)
    assert check.record_book(100, view(), 4 * MS) == ()
    assert check.record_book(99, view(), 5 * MS) == ()
    assert check.counters.book_regressions == 2
    assert check.pending == 1


def test_the_ticker_history_is_bounded_by_count_and_by_age() -> None:
    check = TopCrossCheck(GRACE, max_tickers=4)
    for index in range(10):
        check.record_ticker(ticker(10 + index), index * MS)
    # newer rows are already held, so the event is settled at once; the row below 12 fell out
    assert check.record_book(12, view(), 20 * MS) == (CheckResult.UNCOVERED,)
    aged = make()
    aged.record_ticker(ticker(1), 0)
    aged.record_ticker(ticker(2), HISTORY_FACTOR * GRACE + 1)
    assert aged.record_book(1, view(), HISTORY_FACTOR * GRACE + 2) == (CheckResult.UNCOVERED,)
    kept = make()
    kept.record_ticker(ticker(1), 0)
    kept.record_ticker(ticker(2), HISTORY_FACTOR * GRACE)  # exactly the horizon: still held
    assert kept.record_book(1, view(), HISTORY_FACTOR * GRACE + 1) == (CheckResult.MATCH,)


def test_a_mismatch_keeps_at_most_three_printable_samples() -> None:
    check = make()
    check.record_ticker(ticker(1), 0)
    for index in range(5):
        check.record_book(10 + index, view(bid_qty="6"), (index + 1) * MS)
    check.record_ticker(ticker(100), 10 * MS)
    assert check.counters.mismatched == 5
    assert len(check.samples) == 3
    assert all(sample.isprintable() and "u=" in sample for sample in check.samples)


@pytest.mark.parametrize("bad", [0, -1, True, 1.5])
def test_the_numbers_of_the_check_are_validated(bad: object) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        TopCrossCheck(bad)  # type: ignore[arg-type]


def test_an_event_waits_for_a_ticker_with_a_larger_id_not_for_an_equal_one() -> None:
    """Only a row with ``u > u_e`` proves that every row with ``u <= u_e`` has been received."""
    check = make()
    check.record_ticker(ticker(90), 0)
    check.record_book(100, view(), 1 * MS)
    assert check.record_ticker(ticker(100), 2 * MS) == ()  # the same id: not yet
    assert check.pending == 1
    assert check.record_ticker(ticker(101), 3 * MS) == (CheckResult.MATCH,)
    assert check.pending == 0


def test_an_event_is_not_compared_at_once_with_the_ticker_that_happens_to_be_there() -> None:
    check = make()
    check.record_ticker(ticker(90, bid_qty="9"), 0)  # an old row that differs from the book
    assert check.record_book(100, view(), 1 * MS) == ()
    assert check.streak == 0
    assert check.counters.mismatched == 0
