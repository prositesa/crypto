"""``LocalOrderBook.mark_desync`` (Phase 3, task T12): the hub withdraws a book it found wrong.

The top cross-check, a REST proof that is ahead of the book and a book that ignores every event are
checks that only the hub can make. It needs a way to take the book out of use from outside: DESYNC,
nothing offered, the buffer dropped, the counter and the reason kept, and a ``reset`` starts again.
"""

import pytest

from tests.unit.domain.order_book_support import (
    base_snapshot,
    make_delta,
    new_book,
    seeded_book,
    state_of,
)
from trader_domain.order_book import ApplyOutcome, BookState, SyncOutcome


def test_a_synced_book_is_withdrawn_and_offers_nothing() -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(95, 105, 94)) is ApplyOutcome.APPLIED
    assert state_of(book) is BookState.SYNCED
    assert book.top() is not None
    assert book.view(2) is not None
    book.mark_desync("top mismatch twice")
    assert state_of(book) is BookState.DESYNC
    assert book.top() is None
    assert book.view(2) is None
    assert book.counters.desyncs == 1
    assert book.last_anomaly == "top mismatch twice"
    assert book.apply(make_delta(106, 110, 105)) is ApplyOutcome.NOT_SYNCED


def test_a_seeded_book_can_be_withdrawn_too() -> None:
    book = seeded_book(100)
    assert state_of(book) is BookState.SEEDED
    book.mark_desync("ignores every event")
    assert state_of(book) is BookState.DESYNC


def test_a_buffering_book_loses_its_buffer() -> None:
    book = new_book()
    book.buffer(make_delta(90, 105, 80))
    assert book.buffered_events == 1
    book.mark_desync("hub restart")
    assert book.buffered_events == 0
    assert state_of(book) is BookState.DESYNC
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.INVALID  # refused in DESYNC


def test_a_withdrawn_book_starts_again_after_a_reset() -> None:
    book = seeded_book(100)
    book.mark_desync("withdrawn")
    book.reset()
    assert state_of(book) is BookState.EMPTY
    assert book.load_snapshot(base_snapshot(200)) is SyncOutcome.SEEDED


def test_the_reason_is_kept_short() -> None:
    book = seeded_book(100)
    book.mark_desync("x" * 500)
    assert book.last_anomaly is not None
    assert len(book.last_anomaly) == 120


@pytest.mark.parametrize("times", [1, 3])
def test_every_withdrawal_is_counted(times: int) -> None:
    book = seeded_book(100)
    for _ in range(times):
        book.mark_desync("again")
    assert book.counters.desyncs == times
