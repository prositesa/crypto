"""The books over the whole hub core (task T12): fake streams, real decoder, store, REST fake.

Frames go through the fake stream transport, the supervisor, the real decoder and the ingest path
into the synchroniser; the snapshot loop reads a scripted REST port; everything runs on a virtual
clock. What is checked here is the WIRING: that a depth frame and a ``bookTicker`` frame reach the
books, that a lost link is rebuilt from scratch, that books which break together end their
connection, that a rotation switches the store without a gap, and that nothing is left running.
"""

from decimal import Decimal

from tests.unit.marketdata.bookkit import refusal
from tests.unit.marketdata.bookrig import (
    BTC,
    TOP_ASK,
    TOP_BID,
    BookRig,
    ask_levels,
    bid_levels,
    book_snapshot,
    depth_frame,
    make_book_rig,
    run_books,
)
from tests.unit.marketdata.hubkit import (
    FSTREAM_PUBLIC,
    S,
    book_ticker_text,
)
from trader.marketdata.link import LinkFailureKind
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import LinkPhase
from trader_domain.order_book import BookState

ETH = "ETHUSDT"
XAU = "XAUUSDT"
NVDA = "NVDAUSDT"


def book_state(books: BookRig, symbol: str = BTC) -> BookState:
    snapshot = books.rig.store.snapshot(symbol)
    assert snapshot is not None
    return snapshot.book_state


async def go_live(books: BookRig, seconds: float = 3) -> None:
    await books.rig.hold(seconds)
    assert books.rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE


def push_depth(
    books: BookRig, symbol: str, first: int, last: int, prev: int, **kwargs: object
) -> None:
    books.rig.peer(FSTREAM_PUBLIC).push_text(
        depth_frame(symbol, first, last, prev, **kwargs)  # type: ignore[arg-type]
    )


def push_ticker(books: BookRig, symbol: str, update_id: int) -> None:
    books.rig.peer(FSTREAM_PUBLIC).push_text(book_ticker_text(symbol, update_id, books.rig.now_ms))


# --- the pipeline ---------------------------------------------------------------------------------


def test_a_watched_symbol_gets_a_synced_book_through_the_whole_pipeline() -> None:
    books = make_book_rig()
    rig = books.rig

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100))
        push_depth(books, BTC, 90, 105, 80)
        await rig.hold(2)
        assert book_state(books) is BookState.SYNCED
        view = rig.view.book(BTC, None)
        assert view is not None
        assert view.bids[0] == TOP_BID
        assert view.asks[0] == TOP_ASK
        assert view.last_update_id == 105
        push_depth(books, BTC, 106, 110, 105, bids=[(TOP_BID[0], Decimal(7))])
        await rig.hold(1)
        again = rig.view.book(BTC, None)
        assert again is not None
        assert again.bids[0] == (TOP_BID[0], Decimal(7))

    run_books(books, scenario)
    assert [(call.symbol, call.limit) for call in books.rest.calls] == [(BTC, 1000)]
    assert books.sync.counters.depth_events == 2
    assert books.rig.store.snapshot(BTC) is not None


def test_nothing_is_requested_for_a_symbol_that_is_not_watched() -> None:
    books = make_book_rig()

    async def scenario() -> None:
        await go_live(books)
        push_depth(books, ETH, 90, 105, 80)
        await books.rig.hold(3)

    run_books(books, scenario)
    assert books.rest.calls == []
    assert books.sync.counters.depth_unwatched == 1


def test_a_quiet_symbol_is_seeded_after_five_seconds_and_joins_with_its_first_event() -> None:
    books = make_book_rig()
    rig = books.rig

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100))
        await rig.hold(7)
        assert book_state(books) is BookState.SEEDED
        assert rig.view.book(BTC, None) is not None
        push_depth(books, BTC, 101, 103, 100)  # pu == L
        await rig.hold(1)
        assert book_state(books) is BookState.SYNCED

    run_books(books, scenario)
    assert len(books.rest.calls) == 1


# --- the top cross-check through the real ingest path -------------------------------------------


def test_matching_book_tops_verify_the_book_and_two_mismatches_rebuild_it() -> None:
    books = make_book_rig()
    rig = books.rig

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100), book_snapshot(220))
        push_depth(books, BTC, 90, 105, 80)
        await rig.hold(2)
        push_ticker(books, BTC, 105)
        push_depth(books, BTC, 106, 110, 105)  # the top does not change
        push_ticker(books, BTC, 111)
        await rig.hold(1)
        assert books.sync.counters.book_tops_checked == 1
        assert book_state(books) is BookState.SYNCED
        # the stream says 6.401 at the bid; the book is told 9: two such events in a row
        push_depth(books, BTC, 112, 115, 110, bids=[(TOP_BID[0], Decimal(9))])
        push_ticker(books, BTC, 116)
        push_depth(books, BTC, 117, 120, 115, bids=[(TOP_BID[0], Decimal(9))])
        push_ticker(books, BTC, 121)
        await rig.hold(1)
        assert books.sync.counters.desyncs == {"TOP_MISMATCH": 1}
        push_depth(books, BTC, 200, 230, 190)
        await rig.hold(2)
        assert book_state(books) is BookState.SYNCED

    run_books(books, scenario)
    assert len(books.rest.calls) == 2
    assert books.rig.store.resyncs() == {BTC: 1}


# --- connections ----------------------------------------------------------------------------------


def test_a_lost_link_is_rebuilt_from_scratch_on_the_next_connection_and_not_charged() -> None:
    books = make_book_rig()
    rig = books.rig

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100), book_snapshot(505))
        push_depth(books, BTC, 90, 105, 80)
        await rig.hold(2)
        assert book_state(books) is BookState.SYNCED
        rig.peer(FSTREAM_PUBLIC).reset_peer()
        await rig.driver.seconds(0.1)
        assert book_state(books) is BookState.DESYNC  # what the dead link delivered is unproven
        assert rig.view.book(BTC, None) is None
        await rig.hold(4)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE
        push_depth(books, BTC, 500, 510, 490)  # the first event after a subscription: unrelated pu
        await rig.hold(2)
        assert book_state(books) is BookState.SYNCED

    run_books(books, scenario)
    assert books.sync.counters.links_lost >= 1
    assert books.sync.counters.desyncs == {}
    assert books.sync.resync_policy.in_window(BTC, books.rig.clock.monotonic_ns()) == 0
    assert len(books.rest.calls) == 2


def test_books_that_break_together_end_their_connection_and_the_link_rebuilds_them() -> None:
    names = (BTC, ETH, XAU, NVDA)
    books = make_book_rig(names)
    rig = books.rig

    async def scenario() -> None:
        await go_live(books)
        for name in names:
            books.rest.serve(name, book_snapshot(100), book_snapshot(600))
            push_depth(books, name, 90, 105, 80)
        await rig.hold(4)
        assert all(book_state(books, name) is BookState.SYNCED for name in names)
        first_generation = rig.status(FSTREAM_PUBLIC).generation
        push_depth(books, BTC, 130, 140, 120)  # a hole in the chain
        await rig.driver.seconds(0.05)
        assert books.sync.counters.common_cause_events == 0
        push_depth(books, ETH, 130, 140, 120)
        await rig.driver.seconds(0.05)
        assert books.sync.counters.common_cause_events == 1
        await rig.hold(6)
        status = rig.status(FSTREAM_PUBLIC)
        assert status.generation > first_generation
        assert status.last_failure is not None
        assert status.last_failure.kind is LinkFailureKind.BOOKS_DESYNC
        for name in names:
            push_depth(books, name, 590, 610, 580)
        await rig.hold(4)
        assert all(book_state(books, name) is BookState.SYNCED for name in names)

    run_books(books, scenario)
    assert books.sync.counters.link_restarts_asked == 1
    for name in names:
        assert books.sync.resync_policy.in_window(name, rig.clock.monotonic_ns()) == 0


# --- rotation -------------------------------------------------------------------------------------


def test_a_rotation_builds_the_new_books_in_parallel_and_the_store_never_loses_the_book() -> None:
    books = make_book_rig(settings_overrides={"rotate_after_h": 1})
    rig = books.rig
    states: list[BookState] = []

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100), book_snapshot(305))
        push_depth(books, BTC, 90, 105, 80)
        await rig.hold(2)
        assert book_state(books) is BookState.SYNCED
        started = rig.transport.attempts(FSTREAM_PUBLIC)[0]
        await rig.hold((started + 3600 * S - 3 * S - rig.clock.monotonic_ns()) / S, step_s=5)
        for second in range(40):
            if second == 6:
                push_depth(books, BTC, 300, 310, 290)  # the replacement delivers its first event
            rig.push_canary()
            await rig.driver.seconds(1)
            states.append(book_state(books))
        assert len(rig.endpoint(FSTREAM_PUBLIC).peers) == 2
        status = rig.status(FSTREAM_PUBLIC)
        assert status.generation == 2
        assert (status.rotations.started, status.rotations.switched) == (1, 1)

    run_books(books, scenario)
    assert set(states) == {BookState.SYNCED}  # there was never a moment without a usable book
    assert books.sync.counters.generations_committed == 1
    assert books.sync.counters.links_lost == 0
    assert books.sync.counters.desyncs == {}
    snapshot = rig.store.snapshot(BTC)
    assert snapshot is not None


def test_a_replacement_whose_books_cannot_be_built_is_given_up_and_the_old_ones_serve() -> None:
    books = make_book_rig(settings_overrides={"rotate_after_h": 1})
    rig = books.rig
    states: list[BookState] = []

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100))
        push_depth(books, BTC, 90, 105, 80)
        await rig.hold(2)
        started = rig.transport.attempts(FSTREAM_PUBLIC)[0]
        await rig.hold((started + 3600 * S - 3 * S - rig.clock.monotonic_ns()) / S, step_s=5)
        # from now on every snapshot request fails: the replacement's books cannot be built
        books.rest.serve(BTC, refusal(MarketRestFault.SERVER_ERROR))
        for _ in range(60):
            rig.push_canary()
            await rig.driver.seconds(1)
            states.append(book_state(books))

    run_books(books, scenario)
    assert set(states) == {BookState.SYNCED}  # the old book served throughout
    assert books.sync.counters.generations_committed == 0
    assert books.sync.counters.generations_discarded == 1
    assert books.sync.counters.snapshot_faults.get("SERVER_ERROR", 0) >= 1
    assert books.rig.status(FSTREAM_PUBLIC).generation == 1
    assert books.rig.status(FSTREAM_PUBLIC).rotations.switched == 0


def test_the_hub_leaves_nothing_behind_when_it_is_stopped() -> None:
    books = make_book_rig()

    async def scenario() -> None:
        await go_live(books)
        books.rest.serve(BTC, book_snapshot(100))
        push_depth(books, BTC, 90, 105, 80)
        await books.rig.hold(2)

    run_books(books, scenario)
    assert books.rest.in_flight == 0
    assert bid_levels()
    assert ask_levels()
