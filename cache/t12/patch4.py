def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


def append(path, text):
    s = open(path, encoding="utf-8", newline="").read()
    open(path, "w", encoding="utf-8", newline="").write(s.rstrip("\n") + "\n" + text)


# --- P2: two calls in flight even when the REST side is slow -------------------------------------
append(
    "tests/unit/marketdata/test_snapshots.py",
    '''

def test_two_calls_are_the_most_in_flight_even_when_the_rest_side_is_slow() -> None:
    names = MANY[:8]
    world = many_world(8)
    world.sync.link_live(PUBLIC, 1)
    for name in names:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, names)
        await harness.driver.seconds(30)

    harness = run_with(world, scenario, round_trip_s=3)
    assert len(harness.rest.calls) == 8
    assert harness.rest.high_water == 2
    assert max(call.in_flight for call in harness.rest.calls) == 2
    assert harness.scheduler.counters.high_water == 2
''',
)

# --- P6: an event waits for a LATER ticker -------------------------------------------------------
append(
    "tests/unit/marketdata/test_topcheck.py",
    '''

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
''',
)

# --- core: A10, A22, deep levels, late ticker, A26 ------------------------------------------------
edit(
    "tests/unit/marketdata/test_book_sync_core.py",
    [
        (
            "    world.feed(BTC, 1_400, 1_410, 1_390)\n    assert [item.symbol for item in world.poll()] == [BTC]\n\n\ndef test_a_second_break_waits",
            "    world.feed(BTC, 1_400, 1_410, 1_390)\n    assert [item.symbol for item in world.poll()] == [BTC]\n    # the rebuild after the cool-off was asked for and counted like any other\n    assert world.sync.counters.resyncs_scheduled == 2\n    assert world.sync.resync_policy.in_window(BTC, world.now) == 1\n\n\ndef test_a_second_break_waits",
        ),
    ],
)
append(
    "tests/unit/marketdata/test_book_sync_core.py",
    '''

def test_the_facts_carry_the_rebuilds_of_the_last_hour() -> None:
    world = synced()
    break_book(world, 1_000)
    rebuild(world, 1_100)
    world.advance(10)
    break_book(world, 1_300)
    assert facts_of(world).resyncs_in_window == 2
    world.advance(3601)
    assert facts_of(world).resyncs_in_window == 0


def test_a_corrupted_deep_level_is_not_found_by_the_top_check_the_known_limit() -> None:
    """Only the touch is compared with ``bookTicker``: the plan names this limit (task T12, T18)."""
    world = synced()
    world.tick(BTC, 100)
    deep = [(ASKS[4][0], Decimal(99))]  # the fifth ask: far from the touch
    for index in range(4):
        base = 106 + index * 10
        world.feed(BTC, base, base + 4, base - 1, asks=deep)
        world.tick(BTC, base + 5)
    assert world.sync.counters.book_tops_checked == 4
    assert facts_of(world).top_mismatch_streak == 0
    assert state_of(world) is BookState.SYNCED
    view = world.world.view.book(BTC, None)
    assert view is not None
    assert view.asks[4] == deep[0]  # the book carries the wrong quantity and nobody noticed


def test_a_ticker_that_moves_the_top_after_the_depth_event_is_no_false_mismatch() -> None:
    world = synced()
    world.tick(BTC, 100)
    world.feed(BTC, 106, 110, 105, bids=[(BIDS[3][0], Decimal(7))])  # a deeper bid; the top is as it was
    world.tick(BTC, 112, bid=(BIDS[0][0], Decimal(8)))  # the top moved at id 112, after the event
    assert facts_of(world).top_mismatch_streak == 0
    assert world.sync.counters.book_tops_checked == 1
    assert state_of(world) is BookState.SYNCED
''',
)
edit(
    "tests/unit/marketdata/test_book_sync_generations.py",
    [
        (
            "    world.advance((REFRESH_CHECK_NS - 1) / S)\n    assert world.poll() == ()  # the first look is a check interval after the build\n",
            "    world.advance((REFRESH_CHECK_NS - 1) / S)\n    assert world.poll() == ()  # the first look is a check interval after the build\n    assert not world.sync.health(world.now)[0].building\n",
        ),
    ],
)
append(
    "tests/unit/marketdata/test_book_sync_generations.py",
    '''

def test_a_generation_is_ready_only_when_every_book_of_it_is_usable() -> None:
    world = many_world(2)
    first, second = MANY[:2]
    world.build_all((first, second))
    world.sync.begin_generation(PUBLIC, 2)
    world.feed(first, 300, 310, 290, generation=2)
    (request,) = [item for item in world.poll() if item.generation == 2]
    assert request.symbol == first
    world.sync.snapshot_arrived(request, ok(snapshot(305)))
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.BUILDING  # one of two
    world.feed(second, 300, 310, 290, generation=2)
    (other,) = [item for item in world.poll() if item.generation == 2]
    world.sync.snapshot_arrived(other, ok(snapshot(305)))
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.READY
''',
)

# --- H2-F4 of the chunk A reviews (cheap, in the area of the books) -----------------------------
open("tests/unit/domain/test_order_book_edges.py", "w", encoding="utf-8", newline="").write(
    '''"""Edges of the order book that the chunk A review found untested (hand-off H2-F4, task T12).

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
'''
)
print("ok")
