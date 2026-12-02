"""The state store and local order books: attach, refresh, view, detach, generations.

The store does not build books (task T12 does); it holds the book of a symbol, copies its state into
the snapshot on request, and serves immutable views of it. A book that is not usable offers no view.
"""

from decimal import Decimal

import pytest

from tests.unit.marketdata.support import make_world
from trader_domain.order_book import (
    ApplyOutcome,
    BookState,
    DepthDelta,
    DepthSnapshot,
    LocalOrderBook,
)

PUBLIC = "fstream/public"


def levels(*pairs: tuple[int, int]) -> tuple[tuple[Decimal, Decimal], ...]:
    return tuple((Decimal(price), Decimal(quantity)) for price, quantity in pairs)


def snapshot(last_update_id: int = 100) -> DepthSnapshot:
    return DepthSnapshot(
        last_update_id=last_update_id,
        event_ms=1,
        tx_ms=1,
        bids=levels((99, 2), (98, 3), (97, 4)),
        asks=levels((101, 2), (102, 3), (103, 4)),
    )


def seeded_book(symbol: str = "BTCUSDT", last_update_id: int = 100) -> LocalOrderBook:
    book = LocalOrderBook(symbol, 100, 1)
    assert book.load_snapshot(snapshot(last_update_id)).value == "SEEDED"
    return book


def event(symbol: str, first_id: int, last_id: int, prev_id: int) -> DepthDelta:
    return DepthDelta(
        symbol=symbol,
        first_id=first_id,
        last_id=last_id,
        prev_id=prev_id,
        event_ms=2,
        tx_ms=2,
        bids=levels((99, 5)),
        asks=(),
    )


# --- attaching ---------------------------------------------------------------------------------


def test_an_attached_book_gives_the_snapshot_its_state_and_last_update_id() -> None:
    world = make_world()
    assert world.store.attach_book("BTCUSDT", seeded_book(), PUBLIC) is None
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert (held.book_state, held.book_last_update_id) == (BookState.SEEDED, 100)
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert links.book == PUBLIC


def test_a_book_that_is_still_buffering_has_no_last_update_id_in_the_snapshot() -> None:
    world = make_world()
    book = LocalOrderBook("BTCUSDT", 100, 1)
    book.buffer(event("BTCUSDT", 100, 105, 90))
    world.store.attach_book("BTCUSDT", book, PUBLIC)
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert (held.book_state, held.book_last_update_id) == (BookState.BUFFERING, None)
    assert world.store.book_view("BTCUSDT", None) is None  # not usable yet: no view


def test_a_book_is_attached_only_to_a_listed_symbol_and_to_its_own() -> None:
    world = make_world()
    with pytest.raises(ValueError, match="listed symbol"):
        world.store.attach_book("AERGOUSDT", seeded_book("AERGOUSDT"), PUBLIC)
    with pytest.raises(ValueError, match="another symbol"):
        world.store.attach_book("BTCUSDT", seeded_book("ETHUSDT"), PUBLIC)
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert held.book_state is BookState.EMPTY


def test_a_new_generation_replaces_the_old_book_and_the_old_one_is_returned() -> None:
    world = make_world()
    first = seeded_book(last_update_id=100)
    second = seeded_book(last_update_id=200)
    world.store.attach_book("BTCUSDT", first, "fstream/public#1")
    assert world.store.attach_book("BTCUSDT", second, "fstream/public#2") is first
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert held.book_last_update_id == 200
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert links.book == "fstream/public#2"


# --- refreshing and reading --------------------------------------------------------------------


def test_refresh_copies_the_new_state_of_the_book_into_the_snapshot() -> None:
    world = make_world()
    book = seeded_book()
    world.store.attach_book("BTCUSDT", book, PUBLIC)
    assert book.apply(event("BTCUSDT", 100, 102, 90)) is ApplyOutcome.APPLIED
    stale = world.store.snapshot("BTCUSDT")
    assert stale is not None
    assert stale.book_state is BookState.SEEDED  # nothing is copied until the owner says so
    world.store.refresh_book("BTCUSDT")
    fresh = world.store.snapshot("BTCUSDT")
    assert fresh is not None
    assert (fresh.book_state, fresh.book_last_update_id) == (BookState.SYNCED, 102)


def test_a_refresh_that_changes_nothing_does_not_replace_the_snapshot() -> None:
    world = make_world()
    world.store.attach_book("BTCUSDT", seeded_book(), PUBLIC)
    before = world.store.snapshot("BTCUSDT")
    world.store.refresh_book("BTCUSDT")
    assert world.store.snapshot("BTCUSDT") is before


def test_a_desynced_book_shows_desync_and_no_last_update_id() -> None:
    world = make_world()
    book = seeded_book()
    world.store.attach_book("BTCUSDT", book, PUBLIC)
    assert book.apply(event("BTCUSDT", 100, 102, 90)) is ApplyOutcome.APPLIED
    assert book.apply(event("BTCUSDT", 110, 112, 105)) is ApplyOutcome.GAP
    world.store.refresh_book("BTCUSDT")
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert (held.book_state, held.book_last_update_id) == (BookState.DESYNC, None)
    assert world.store.book_view("BTCUSDT", None) is None


def test_refreshing_a_symbol_without_a_book_or_unknown_does_nothing() -> None:
    world = make_world()
    before = world.store.snapshot("BTCUSDT")
    world.store.refresh_book("BTCUSDT")
    world.store.refresh_book("NOPE")
    assert world.store.snapshot("BTCUSDT") is before


def test_the_view_is_the_books_own_view_and_is_cached_per_book_version() -> None:
    world = make_world()
    book = seeded_book()
    world.store.attach_book("BTCUSDT", book, PUBLIC)
    view = world.store.book_view("BTCUSDT", 2)
    assert view is not None
    assert view == book.view(2)
    assert world.store.book_view("BTCUSDT", 2) is view  # no rebuild between two events
    assert len(view.bids) == 2
    assert view.bids[0] == (Decimal(99), Decimal(2))
    book.apply(event("BTCUSDT", 100, 102, 90))
    changed = world.store.book_view("BTCUSDT", 2)
    assert changed is not None
    assert changed is not view
    assert changed.last_update_id == 102
    assert changed.bids[0] == (Decimal(99), Decimal(5))


def test_a_view_cannot_be_changed() -> None:
    world = make_world()
    world.store.attach_book("BTCUSDT", seeded_book(), PUBLIC)
    view = world.store.book_view("BTCUSDT", None)
    assert view is not None
    with pytest.raises(AttributeError):
        view.symbol = "OTHER"  # type: ignore[misc]
    assert isinstance(view.bids, tuple)


def test_a_symbol_without_a_book_or_unknown_has_no_view() -> None:
    world = make_world()
    assert world.store.book_view("BTCUSDT", None) is None
    assert world.store.book_view("NOPE", 5) is None


def test_detaching_a_book_returns_it_and_resets_the_snapshot() -> None:
    world = make_world()
    book = seeded_book()
    world.store.attach_book("BTCUSDT", book, PUBLIC)
    assert world.store.detach_book("BTCUSDT") is book
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert (held.book_state, held.book_last_update_id) == (BookState.EMPTY, None)
    assert world.store.book_view("BTCUSDT", None) is None
    assert world.store.detach_book("BTCUSDT") is None
    assert world.store.detach_book("NOPE") is None
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert links.book is None
    assert book.state is BookState.SEEDED  # the store never changes a book it does not own
