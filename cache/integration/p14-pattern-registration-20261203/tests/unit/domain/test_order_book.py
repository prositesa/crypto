"""The local order book state machine at L0 (ARCHITECTURE.md AR-P-03; Phase 3 task T4, decision D2).

The expectations come from the Futures local order book rule and from the captured wire data of
2026-10-10 (see data/README.md), not from the code under test. The id arithmetic in the tables is
written out in the comments of each case: snapshot id L = 100 unless stated, an event is written
(U, u, pu). Replays of the captured sequences are in test_order_book_sync_replay.py and the random
exploration is in test_order_book_properties.py.
"""

import ast
import dataclasses
from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.order_book_support import (
    BASE_ASKS,
    BASE_BIDS,
    TEST_SYMBOL,
    base_snapshot,
    known_levels,
    make_delta,
    make_snapshot,
    new_book,
    number,
    seeded_book,
    state_of,
)
from trader_domain import order_book
from trader_domain.order_book import (
    MAX_LEVELS_PER_SIDE,
    MAX_UPDATE_ID,
    ApplyOutcome,
    BookSide,
    BookState,
    DepthDelta,
    DepthSnapshot,
    LocalOrderBook,
    SyncOutcome,
    depth_within,
    walk_book,
)

SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "order_book.py"
VALID_DELTA = make_delta(10, 15, 5, bids=(("100", "1"),), asks=(("101", "2"),))
CHINESE_SYMBOL = "币安人生USDT"
TOLERANCE = Decimal("1e-25")
"""The book computes with 40 digits and a test thread with 28: compare with a margin."""


def synced_book(last_update_id: int = 110) -> LocalOrderBook:
    """The small book, joined to the stream: snapshot 100, then one empty event ending at 110."""
    book = seeded_book(100)
    assert last_update_id >= 110
    outcome = book.apply(make_delta(101, last_update_id, 100))
    assert outcome is ApplyOutcome.APPLIED
    assert book.state is BookState.SYNCED
    return book


def desynced_book() -> LocalOrderBook:
    book = synced_book()
    assert book.apply(make_delta(150, 160, 120)) is ApplyOutcome.GAP
    assert book.state is BookState.DESYNC
    return book


def stale_book() -> LocalOrderBook:
    book = new_book()
    book.buffer(make_delta(105, 110, 102))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    assert book.state is BookState.STALE_SNAPSHOT
    return book


def buffering_book() -> LocalOrderBook:
    book = new_book()
    book.buffer(make_delta(101, 110, 100))
    assert book.state is BookState.BUFFERING
    return book


def limited_book() -> LocalOrderBook:
    book = synced_book()
    book.mark_resync_limited()
    return book


# --- the records ---------------------------------------------------------------------------


def test_a_valid_delta_is_accepted_immutable_and_hashable() -> None:
    assert VALID_DELTA.fault() is None
    assert hash(VALID_DELTA) == hash(dataclasses.replace(VALID_DELTA))
    with pytest.raises(dataclasses.FrozenInstanceError):
        VALID_DELTA.last_id = 99  # type: ignore[misc]


def test_a_delta_accepts_what_the_exchange_sends() -> None:
    zero_quantity = make_delta(10, 10, 5, bids=(("100", "0"),))  # a removal
    empty = make_delta(10, 12, 9)  # no level at all
    chinese = make_delta(10, 12, 9, symbol=CHINESE_SYMBOL)
    edge = make_delta(MAX_UPDATE_ID, MAX_UPDATE_ID, MAX_UPDATE_ID - 1)
    assert [zero_quantity.fault(), empty.fault(), chinese.fault(), edge.fault()] == [None] * 4


DELTA_REFUSALS: list[tuple[str, dict[str, Any], str]] = [
    ("bool id", {"first_id": True}, "first_id"),
    ("float id", {"last_id": 15.0}, "last_id"),
    ("negative id", {"prev_id": -1}, "prev_id"),
    ("id beyond int64", {"last_id": MAX_UPDATE_ID + 1}, "last_id"),
    ("first after last", {"first_id": 16}, "greater than last_id"),
    ("pu equal to first", {"prev_id": 10}, "smaller than first_id"),
    ("pu above first", {"prev_id": 11}, "smaller than first_id"),
    ("negative time", {"event_ms": -1}, "event_ms"),
    ("bool time", {"tx_ms": True}, "tx_ms"),
    ("empty symbol", {"symbol": ""}, "symbol"),
    ("symbol with a space", {"symbol": "BTC USDT"}, "symbol"),
    ("symbol not a string", {"symbol": 5}, "symbol"),
    ("levels as a list", {"bids": [(Decimal(1), Decimal(1))]}, "tuple"),
    ("level of three", {"bids": ((Decimal(1), Decimal(1), Decimal(1)),)}, "pair"),
    ("level not a tuple", {"asks": (["1", "1"],)}, "pair"),
    ("float price", {"bids": ((1.5, Decimal(1)),)}, "Decimals"),
    ("string quantity", {"bids": ((Decimal(1), "1"),)}, "Decimals"),
    ("zero price", {"bids": ((Decimal(0), Decimal(1)),)}, "price must be positive"),
    ("negative price", {"asks": ((Decimal(-1), Decimal(1)),)}, "price must be positive"),
    ("nan price", {"bids": ((Decimal("NaN"), Decimal(1)),)}, "finite"),
    ("infinite price", {"bids": ((Decimal("Infinity"), Decimal(1)),)}, "finite"),
    ("negative quantity", {"asks": ((Decimal(1), Decimal(-1)),)}, "must not be negative"),
    ("nan quantity", {"asks": ((Decimal(1), Decimal("NaN")),)}, "finite"),
    ("signalling nan quantity", {"asks": ((Decimal(1), Decimal("sNaN")),)}, "finite"),
    ("absurd exponent", {"bids": ((Decimal("1E+31"), Decimal(1)),)}, "out of range"),
    (
        "one price twice",
        {"bids": ((Decimal(1), Decimal(1)), (Decimal("1.0"), Decimal(2)))},
        "twice",
    ),
    (
        "too many levels",
        {"asks": tuple((Decimal(i + 1), Decimal(1)) for i in range(MAX_LEVELS_PER_SIDE + 1))},
        "more than",
    ),
]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [(changes, reason) for _, changes, reason in DELTA_REFUSALS],
    ids=[name for name, _, _ in DELTA_REFUSALS],
)
def test_a_malformed_delta_is_refused_when_it_is_built(
    changes: dict[str, Any], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        dataclasses.replace(VALID_DELTA, **changes)


def test_a_snapshot_accepts_a_real_shape_and_refuses_junk() -> None:
    assert base_snapshot(100, requested_limit=10).requested_limit == 10
    empty = make_snapshot(7, (), ())  # an expired contract answers 200 with empty sides
    assert empty.bids == ()
    assert empty.asks == ()


SNAPSHOT_REFUSALS: list[tuple[str, dict[str, Any], str]] = [
    ("bool id", {"last_update_id": True}, "last_update_id"),
    ("negative id", {"last_update_id": -1}, "last_update_id"),
    ("bids ascending", {"bids": ((Decimal(1), Decimal(1)), (Decimal(2), Decimal(1)))}, "ordered"),
    ("bids repeated", {"bids": ((Decimal(2), Decimal(1)), (Decimal(2), Decimal(1)))}, "ordered"),
    ("asks descending", {"asks": ((Decimal(3), Decimal(1)), (Decimal(2), Decimal(1)))}, "ordered"),
    ("zero quantity", {"asks": ((Decimal(3), Decimal(0)),)}, "must be positive"),
    ("negative quantity", {"bids": ((Decimal(3), Decimal(-1)),)}, "must be positive"),
    ("list of levels", {"asks": [(Decimal(3), Decimal(1))]}, "tuple"),
    ("limit zero", {"requested_limit": 0}, "requested_limit"),
    ("limit bool", {"requested_limit": True}, "requested_limit"),
    ("limit below the levels", {"requested_limit": 3}, "requested limit"),
    ("time not an int", {"tx_ms": 1.5}, "tx_ms"),
]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [(changes, reason) for _, changes, reason in SNAPSHOT_REFUSALS],
    ids=[name for name, _, _ in SNAPSHOT_REFUSALS],
)
def test_a_malformed_snapshot_is_refused_when_it_is_built(
    changes: dict[str, Any], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        dataclasses.replace(base_snapshot(100), **changes)


def descending(count: int) -> tuple[tuple[Decimal, Decimal], ...]:
    """``count`` bid levels, best first, strictly descending prices."""
    return tuple((Decimal(count - index), Decimal(1)) for index in range(count))


def ascending(count: int) -> tuple[tuple[Decimal, Decimal], ...]:
    """``count`` ask levels, best first, strictly ascending prices."""
    return tuple((Decimal(index + 1), Decimal(1)) for index in range(count))


@pytest.mark.parametrize("side", ["bids", "asks"])
def test_a_snapshot_side_is_capped_at_the_level_bound_exactly(side: str) -> None:
    """The cap is MAX_LEVELS_PER_SIDE: that many levels pass, one more is refused (each side)."""
    build = descending if side == "bids" else ascending
    at_cap: dict[str, Any] = {side: build(MAX_LEVELS_PER_SIDE)}
    over: dict[str, Any] = {side: build(MAX_LEVELS_PER_SIDE + 1)}
    accepted = dataclasses.replace(base_snapshot(100), **at_cap)
    assert len(getattr(accepted, side)) == MAX_LEVELS_PER_SIDE
    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):
        dataclasses.replace(base_snapshot(100), **over)


@pytest.mark.parametrize("side", ["bids", "asks"])
def test_a_delta_side_is_capped_at_the_level_bound_exactly(side: str) -> None:
    at_cap: dict[str, Any] = {side: ascending(MAX_LEVELS_PER_SIDE)}
    over: dict[str, Any] = {side: ascending(MAX_LEVELS_PER_SIDE + 1)}
    accepted = dataclasses.replace(VALID_DELTA, **at_cap)
    assert len(getattr(accepted, side)) == MAX_LEVELS_PER_SIDE
    with pytest.raises(ValueError, match=f"{side} holds more than {MAX_LEVELS_PER_SIDE} levels"):
        dataclasses.replace(VALID_DELTA, **over)


def test_the_book_refuses_a_nonsense_configuration() -> None:
    for symbol, buffer_events, min_levels in (
        ("", 10, 3),
        ("BTCUSDT", 0, 3),
        ("BTCUSDT", 10, 0),
        ("BTCUSDT", True, 3),
        ("BTCUSDT", 10, False),
    ):
        with pytest.raises(ValueError, match=r"symbol|max_buffer_events|min_levels"):
            LocalOrderBook(symbol, buffer_events, min_levels)


# --- buffering ------------------------------------------------------------------------------


def test_events_are_buffered_until_a_snapshot_and_counted() -> None:
    book = new_book()
    assert book.state is BookState.EMPTY
    assert book.buffer(make_delta(90, 96, 80)) is BookState.BUFFERING
    assert book.buffer(make_delta(97, 99, 96)) is BookState.BUFFERING
    assert (book.buffered_events, book.counters.events_buffered) == (2, 2)
    assert book.counters.buffer_high_water == 2
    assert book.top() is None
    assert book.view() is None
    assert book.last_update_id is None


def test_a_full_buffer_is_discarded_and_the_book_desyncs() -> None:
    book = new_book(max_buffer_events=3)
    for first in (10, 20, 30):
        book.buffer(make_delta(first, first + 5, first - 5))
    assert book.state is BookState.BUFFERING
    assert book.buffer(make_delta(40, 45, 35)) is BookState.DESYNC
    counters = book.counters
    assert (counters.buffer_overflows, counters.desyncs, counters.buffer_high_water) == (1, 1, 3)
    assert book.buffered_events == 0
    assert book.apply(make_delta(50, 55, 45)) is ApplyOutcome.NOT_SYNCED


def test_an_invalid_buffered_event_desyncs_instead_of_being_dropped() -> None:
    """A lost event breaks the chain, so a bad one must not just disappear."""
    book = new_book()
    foreign = make_delta(90, 96, 80, symbol="OTHERUSDT")
    assert book.buffer(foreign) is BookState.DESYNC
    assert book.counters.invalid_events == 1
    assert book.last_anomaly == "event for another symbol"


# --- joining a snapshot to buffered events (rule 2) ------------------------------------------

# Snapshot id L = 100. The buffered event (U, u, pu) either joins the snapshot or it does not.
JOINING: list[tuple[tuple[int, int, int], str]] = [
    ((98, 105, 90), "U<L<u straddle"),
    ((100, 105, 90), "U==L"),
    ((95, 100, 90), "u==L"),
    ((100, 100, 90), "U==u==L single id"),
    ((101, 110, 100), "pu==L, U==L+1"),
    ((105, 110, 100), "pu==L and the ids jump (U>L+1): no covering range"),
]
NON_JOINING: list[tuple[tuple[int, int, int], str]] = [
    ((101, 110, 99), "pu<L<U: the snapshot lies between two events"),
    ((105, 110, 102), "U>L and pu>L: events were missed"),
    ((150, 160, 140), "far newer than the snapshot"),
]
JOINING_EVENTS = [pytest.param(event, id=name) for event, name in JOINING]
NON_JOINING_EVENTS = [pytest.param(event, id=name) for event, name in NON_JOINING]
# What the Spot rule (first event with U <= L + 1 <= u) would not find: u == L and a pu jump.
SPOT_BLIND = {(95, 100, 90), (100, 100, 90), (105, 110, 100)}


@pytest.mark.parametrize("event", JOINING_EVENTS)
def test_a_buffered_event_that_joins_the_snapshot_syncs_the_book(
    event: tuple[int, int, int],
) -> None:
    first, last, prev = event
    book = new_book()
    book.buffer(make_delta(first, last, prev, bids=(("100", "9"),), asks=(("101", "8"),)))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
    assert book.state is BookState.SYNCED
    assert book.last_update_id == last
    top = book.top()
    assert top is not None
    assert (top.bid, top.bid_quantity, top.ask, top.ask_quantity) == (
        number("100"),
        number("9"),
        number("101"),
        number("8"),
    )
    assert book.counters.events_applied == 1
    assert book.buffered_events == 0


@pytest.mark.parametrize("event", NON_JOINING_EVENTS)
def test_a_buffered_event_that_does_not_join_marks_the_snapshot_stale(
    event: tuple[int, int, int],
) -> None:
    first, last, prev = event
    book = new_book()
    book.buffer(make_delta(first, last, prev))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    assert book.state is BookState.STALE_SNAPSHOT
    assert book.buffered_events == 1  # kept for the next snapshot
    assert book.counters.stale_snapshots == 1
    assert book.top() is None
    assert book.last_update_id is None


def test_the_spot_form_of_the_first_event_rule_is_not_the_futures_rule() -> None:
    """``U <= L + 1 <= u`` finds no starting event in three of the six joining forms; ours joins."""
    blind = set()
    for (first, last, prev), _ in JOINING:
        book = new_book()
        book.buffer(make_delta(first, last, prev))
        assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
        if not first <= 100 + 1 <= last:
            blind.add((first, last, prev))
    assert blind == SPOT_BLIND


def test_events_that_arrived_before_the_snapshot_stay_buffered_and_old_ones_are_dropped() -> None:
    book = new_book()
    book.buffer(make_delta(80, 90, 70))  # u < L: dropped
    book.buffer(make_delta(91, 96, 90))  # u < L: dropped
    book.buffer(make_delta(98, 105, 96, bids=(("100", "6"),)))  # joins
    book.buffer(make_delta(106, 108, 105, bids=(("100", "7"),)))  # chained
    book.buffer(make_delta(109, 120, 108, asks=(("101", "3"),)))  # chained
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
    counters = book.counters
    assert (counters.events_dropped_old, counters.events_applied) == (2, 3)
    assert book.last_update_id == 120
    top = book.top()
    assert top is not None
    assert (top.bid_quantity, top.ask_quantity) == (number("7"), number("3"))


def test_an_empty_buffer_after_dropping_seeds_the_book() -> None:
    book = new_book()
    book.buffer(make_delta(80, 90, 70))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SEEDED
    assert book.state is BookState.SEEDED
    assert book.last_update_id == 100
    assert book.top() is not None


def test_a_snapshot_without_any_event_seeds_the_book() -> None:
    book = new_book()
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SEEDED
    assert book.state is BookState.SEEDED


def test_a_chain_break_inside_the_buffer_is_a_gap() -> None:
    book = new_book()
    book.buffer(make_delta(98, 105, 96))  # joins
    book.buffer(make_delta(120, 130, 110))  # pu 110 but the last u is 105
    book.buffer(make_delta(131, 140, 130))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.GAP
    assert book.state is BookState.DESYNC
    assert book.counters.gaps == 1
    assert book.buffered_events == 0
    assert book.top() is None


def test_a_duplicate_inside_the_buffer_is_ignored_not_a_gap() -> None:
    book = new_book()
    book.buffer(make_delta(98, 105, 96, bids=(("100", "6"),)))
    book.buffer(make_delta(98, 105, 96, bids=(("100", "6"),)))
    book.buffer(make_delta(106, 110, 105))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
    assert (book.counters.events_applied, book.counters.events_ignored_old) == (2, 1)


def test_a_stale_snapshot_keeps_the_buffer_for_the_next_one() -> None:
    book = stale_book()
    assert book.buffer(make_delta(111, 120, 110)) is BookState.STALE_SNAPSHOT  # still buffering
    assert book.buffered_events == 2
    # Snapshot 104 is still older than the first buffered event (105, 110, 102): U > 104, pu != 104.
    assert book.load_snapshot(base_snapshot(104)) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    # Snapshot 108 lies inside that event (105 <= 108 <= 110), and the second event chains on it.
    assert book.load_snapshot(base_snapshot(108)) is SyncOutcome.SYNCED
    assert book.last_update_id == 120
    assert book.counters.stale_snapshots == 2


def test_an_invalid_snapshot_is_reported_as_invalid_and_desyncs() -> None:
    book = new_book()
    book.buffer(make_delta(98, 105, 96))
    crossed = make_snapshot(100, (("101", "1"), ("100", "1"), ("99", "1")), BASE_ASKS)
    assert book.load_snapshot(crossed) is SyncOutcome.INVALID
    assert book.state is BookState.DESYNC
    assert book.counters.crossed == 1


@pytest.mark.parametrize(
    ("bids", "asks"),
    [
        (BASE_BIDS[:2], BASE_ASKS),  # two bids, three needed
        (BASE_BIDS, BASE_ASKS[:2]),
        ((), ()),  # an expired contract: empty sides, HTTP 200
    ],
    ids=["thin bids", "thin asks", "empty sides"],
)
def test_a_thin_snapshot_is_invalid(
    bids: tuple[tuple[str, str], ...], asks: tuple[tuple[str, str], ...]
) -> None:
    book = new_book()
    assert book.load_snapshot(make_snapshot(100, bids, asks)) is SyncOutcome.INVALID
    assert book.state is BookState.DESYNC
    assert book.counters.thin == 1


def test_the_min_levels_boundary_of_a_snapshot() -> None:
    three = (BASE_BIDS[:3], BASE_ASKS[:3])
    assert new_book().load_snapshot(make_snapshot(100, *three)) is SyncOutcome.SEEDED
    two = (BASE_BIDS[:2], BASE_ASKS[:2])
    assert new_book().load_snapshot(make_snapshot(100, *two)) is SyncOutcome.INVALID


# --- a seeded book (rule 3) ---------------------------------------------------------------------


def test_a_seeded_book_ignores_older_events_and_joins_on_the_first_covering_one() -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(80, 90, 70)) is ApplyOutcome.IGNORED_OLD
    assert book.apply(make_delta(91, 99, 90)) is ApplyOutcome.IGNORED_OLD
    assert state_of(book) is BookState.SEEDED
    assert book.apply(make_delta(98, 105, 96, bids=(("100", "6"),))) is ApplyOutcome.APPLIED
    assert state_of(book) is BookState.SYNCED
    assert book.last_update_id == 105
    assert book.counters.events_ignored_old == 2


@pytest.mark.parametrize("event", JOINING_EVENTS)
def test_a_seeded_book_joins_on_every_covering_form(event: tuple[int, int, int]) -> None:
    first, last, prev = event
    book = seeded_book(100)
    assert book.apply(make_delta(first, last, prev)) is ApplyOutcome.APPLIED
    assert (book.state, book.last_update_id) == (BookState.SYNCED, last)


@pytest.mark.parametrize("event", NON_JOINING_EVENTS)
def test_a_seeded_book_with_a_hole_after_the_snapshot_is_a_gap(event: tuple[int, int, int]) -> None:
    first, last, prev = event
    book = seeded_book(100)
    assert book.apply(make_delta(first, last, prev)) is ApplyOutcome.GAP
    assert book.state is BookState.DESYNC
    assert book.counters.gaps == 1


def test_a_seeded_book_with_the_event_ending_exactly_at_the_snapshot_id_joins() -> None:
    """u == L is not older than the snapshot: it is the event the snapshot was taken at."""
    book = seeded_book(100)
    assert book.apply(make_delta(95, 100, 90, bids=(("100", "5"),))) is ApplyOutcome.APPLIED
    assert (book.state, book.last_update_id) == (BookState.SYNCED, 100)


# --- a synced book (rule 4) ---------------------------------------------------------------------


def test_the_chain_continues_when_pu_equals_the_last_u() -> None:
    book = synced_book(110)
    assert book.apply(make_delta(111, 120, 110, bids=(("100", "7"),))) is ApplyOutcome.APPLIED
    top = book.top()
    assert top is not None
    assert (book.last_update_id, top.bid_quantity) == (120, number("7"))


def test_a_jump_in_the_ids_is_normal_when_pu_matches() -> None:
    """Update ids are one global counter shared by every symbol: U is almost never last u + 1."""
    book = synced_book(110)
    assert book.apply(make_delta(5_000, 5_010, 110)) is ApplyOutcome.APPLIED
    assert book.last_update_id == 5_010


def test_a_duplicate_event_changes_nothing() -> None:
    book = synced_book(110)
    book.apply(make_delta(111, 120, 110, bids=(("100", "7"),)))
    levels, version, counters = known_levels(book), book.version, book.counters
    duplicate = make_delta(111, 120, 110, bids=(("100", "7"),))
    assert book.apply(duplicate) is ApplyOutcome.IGNORED_OLD
    assert (known_levels(book), book.version, book.last_update_id) == (levels, version, 120)
    assert book.state is BookState.SYNCED
    assert book.counters.events_ignored_old == counters.events_ignored_old + 1


def test_an_event_ending_exactly_at_the_last_u_is_a_duplicate_not_a_gap() -> None:
    book = synced_book(110)
    assert book.apply(make_delta(105, 110, 102)) is ApplyOutcome.IGNORED_OLD
    assert book.state is BookState.SYNCED


def test_an_older_event_is_ignored() -> None:
    book = synced_book(110)
    assert book.apply(make_delta(30, 40, 20)) is ApplyOutcome.IGNORED_OLD


@pytest.mark.parametrize(
    "event",
    [
        pytest.param((115, 120, 112), id="a dropped event: pu above the last u"),
        pytest.param((111, 120, 109), id="pu below the last u"),
        pytest.param((108, 120, 100), id="overlapping range, unrelated pu"),
        pytest.param((111, 120, 105), id="pu equals an older u"),
    ],
)
def test_a_pu_that_does_not_match_is_a_gap_and_the_book_desyncs(
    event: tuple[int, int, int],
) -> None:
    first, last, prev = event
    book = synced_book(110)
    levels, last_id = known_levels(book), book.last_update_id
    assert book.apply(make_delta(first, last, prev, bids=(("100", "9"),))) is ApplyOutcome.GAP
    assert book.state is BookState.DESYNC
    assert (known_levels(book), book.last_update_id) == (levels, last_id)  # nothing was applied
    assert book.counters.gaps == 1
    assert book.top() is None
    assert book.view() is None
    assert book.last_anomaly is not None
    assert "gap" in book.last_anomaly


def test_a_reordered_pair_of_events_is_detected() -> None:
    book = synced_book(110)
    first = make_delta(111, 120, 110)
    second = make_delta(121, 130, 120)
    assert book.apply(second) is ApplyOutcome.GAP
    assert book.state is BookState.DESYNC
    assert book.apply(first) is ApplyOutcome.NOT_SYNCED


def test_quantities_are_absolute_and_levels_keep_their_order() -> None:
    book = synced_book(110)
    book.apply(
        make_delta(
            111,
            120,
            110,
            bids=(("100", "9"), ("99.5", "1")),  # change one level, add one in between
            asks=(("100.5", "6"),),  # a new best ask
        )
    )
    view = book.view()
    assert view is not None
    assert view.bids == tuple(
        (number(price), number(quantity))
        for price, quantity in (("100", "9"), ("99.5", "1"), ("99", "4"), ("98", "3"), ("97", "2"))
    )
    assert view.asks == tuple(
        (number(price), number(quantity))
        for price, quantity in (
            ("100.5", "6"),
            ("101", "5"),
            ("102", "4"),
            ("103", "3"),
            ("104", "2"),
        )
    )


def test_a_zero_quantity_removes_the_level_and_the_touch_moves() -> None:
    book = synced_book(110)
    book.apply(make_delta(111, 120, 110, bids=(("100", "0"),), asks=(("101", "0"),)))
    top = book.top()
    assert top is not None
    assert (top.bid, top.ask) == (number("99"), number("102"))
    bids, asks = known_levels(book)
    assert number("100") not in bids
    assert number("101") not in asks


def test_removing_a_level_that_was_never_known_is_normal() -> None:
    """LIVE 2026-10-10: 1,397 such removals on BTCUSDT in one run (1000-level snapshot)."""
    book = synced_book(110)
    before = known_levels(book)
    unknown_inside_the_range = (("98.5", "0"),)
    assert book.apply(make_delta(111, 120, 110, unknown_inside_the_range)) is ApplyOutcome.APPLIED
    assert known_levels(book) == before
    assert book.counters.unknown_level_removals == 1
    assert book.state is BookState.SYNCED


def test_a_crossed_book_is_reported_and_the_book_desyncs() -> None:
    for bids, asks in (
        ((("101", "1"),), ()),  # a bid at the best ask: locked
        ((("105", "1"),), ()),  # a bid above the best ask: crossed
        ((), (("100", "1"),)),  # an ask at the best bid
        ((), (("99", "1"),)),  # an ask below the best bid
    ):
        book = synced_book(110)
        assert book.apply(make_delta(111, 120, 110, bids, asks)) is ApplyOutcome.CROSSED
        assert book.state is BookState.DESYNC
        assert book.counters.crossed == 1
        assert book.top() is None


@pytest.mark.parametrize(
    ("bids", "outcome"),
    [
        ((("100", "0"),), ApplyOutcome.APPLIED),  # 3 levels left: exactly min_levels
        ((("100", "0"), ("99", "0")), ApplyOutcome.THIN),  # 2 left
        ((("100", "0"), ("99", "0"), ("98", "0"), ("97", "0")), ApplyOutcome.THIN),  # empty
    ],
    ids=["at the minimum", "below the minimum", "empty side"],
)
def test_a_side_below_min_levels_is_thin(
    bids: tuple[tuple[str, str], ...], outcome: ApplyOutcome
) -> None:
    book = synced_book(110)
    assert book.apply(make_delta(111, 120, 110, bids)) is outcome
    expected = BookState.SYNCED if outcome is ApplyOutcome.APPLIED else BookState.DESYNC
    assert book.state is expected
    assert book.counters.thin == (0 if outcome is ApplyOutcome.APPLIED else 1)


def test_a_thin_ask_side_is_thin_too() -> None:
    book = synced_book(110)
    asks = tuple((price, "0") for price, _ in BASE_ASKS)
    assert book.apply(make_delta(111, 120, 110, asks=asks)) is ApplyOutcome.THIN


# --- invalid input that got around the constructor -------------------------------------------


def _corrupted(**changes: object) -> DepthDelta:
    """A valid delta whose fields were changed AFTER construction (as a buggy decoder could)."""
    delta = make_delta(111, 120, 110, bids=(("100", "6"),))
    for name, value in changes.items():
        object.__setattr__(delta, name, value)
    return delta


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(((number("100"), number("-1")),), id="negative quantity"),
        pytest.param(((number("100"), number("NaN")),), id="nan quantity"),
        pytest.param(((number("NaN"), number("1")),), id="nan price"),
        pytest.param(((number("0"), number("1")),), id="zero price"),
        pytest.param(((number("Infinity"), number("1")),), id="infinite price"),
        pytest.param(((100.5, number("1")),), id="float price"),
    ],
)
def test_a_corrupted_delta_is_invalid_and_leaves_the_book_untouched(
    bad: tuple[tuple[object, object], ...],
) -> None:
    book = synced_book(110)
    levels, last_id, version = known_levels(book), book.last_update_id, book.version
    assert book.apply(_corrupted(bids=bad)) is ApplyOutcome.INVALID
    assert (known_levels(book), book.last_update_id, book.version) == (levels, last_id, version)
    assert book.state is BookState.DESYNC
    assert book.counters.invalid_events == 1


def test_an_event_for_another_symbol_is_invalid() -> None:
    book = synced_book(110)
    foreign = make_delta(111, 120, 110, symbol="OTHERUSDT")
    assert book.apply(foreign) is ApplyOutcome.INVALID
    assert book.state is BookState.DESYNC

    seeded = seeded_book(100)
    assert seeded.apply(foreign) is ApplyOutcome.INVALID
    assert seeded.state is BookState.DESYNC


def test_something_that_is_not_a_delta_is_invalid() -> None:
    book = synced_book(110)
    not_a_delta: Any = {"U": 111, "u": 120, "pu": 110}
    assert book.apply(not_a_delta) is ApplyOutcome.INVALID
    assert book.state is BookState.DESYNC


def test_a_corrupted_event_in_the_buffer_does_not_reach_the_book() -> None:
    book = new_book()
    assert book.buffer(_corrupted(asks=((number("101"), number("-5")),))) is BookState.DESYNC


# --- calls in the wrong state -----------------------------------------------------------------


@pytest.mark.parametrize(
    "factory",
    [new_book, buffering_book, desynced_book, stale_book, limited_book],
    ids=["EMPTY", "BUFFERING", "DESYNC", "STALE_SNAPSHOT", "RESYNC_LIMITED"],
)
def test_apply_does_nothing_unless_the_book_is_seeded_or_synced(
    factory: Any,
) -> None:
    book: LocalOrderBook = factory()
    state, buffered = book.state, book.buffered_events
    before = known_levels(book)
    assert book.apply(make_delta(111, 120, 110)) is ApplyOutcome.NOT_SYNCED
    assert (book.state, book.buffered_events, known_levels(book)) == (state, buffered, before)
    assert book.counters.events_not_synced == 1


@pytest.mark.parametrize(
    "factory",
    [synced_book, seeded_book, desynced_book, limited_book],
    ids=["SYNCED", "SEEDED", "DESYNC", "RESYNC_LIMITED"],
)
def test_buffer_and_load_snapshot_are_refused_outside_their_states(factory: Any) -> None:
    book: LocalOrderBook = factory()
    state, last_id = book.state, book.last_update_id
    assert book.buffer(make_delta(200, 210, 190)) is state
    assert book.load_snapshot(base_snapshot(300)) is SyncOutcome.INVALID
    assert (book.state, book.last_update_id) == (state, last_id)
    assert book.buffered_events == 0
    assert book.counters.refused_calls == 2


# --- reset and the resync limit ---------------------------------------------------------------


def test_reset_returns_to_empty_keeps_the_counters_and_moves_the_version_on() -> None:
    book = synced_book(110)
    version = book.version
    book.reset()
    assert book.state is BookState.EMPTY
    assert (book.last_update_id, book.buffered_events, book.top(), book.view()) == (
        None,
        0,
        None,
        None,
    )
    assert known_levels(book) == ({}, {})
    assert book.version > version
    assert book.counters.resets == 1
    assert book.counters.events_applied == 1  # counters are cumulative
    assert book.load_snapshot(base_snapshot(500)) is SyncOutcome.SEEDED


def test_reset_leaves_every_other_state() -> None:
    for factory in (desynced_book, stale_book, buffering_book, limited_book):
        book: LocalOrderBook = factory()
        book.reset()
        assert book.state is BookState.EMPTY
        assert book.buffered_events == 0


def test_a_resync_limited_book_is_withheld_until_reset() -> None:
    book = limited_book()
    assert book.state is BookState.RESYNC_LIMITED
    assert book.top() is None
    assert book.view() is None
    assert known_levels(book) == ({}, {})
    assert book.counters.resync_limited == 1
    book.reset()
    assert state_of(book) is BookState.EMPTY


# --- the frontier: what the book knows (rule 6) -----------------------------------------------


def test_a_level_beyond_the_snapshot_range_is_ignored_and_counted() -> None:
    """Limit 4 with 4 levels per side: the snapshot is cut off at 97 (bids) and 104 (asks)."""
    book = seeded_book(100, requested_limit=4)
    book.apply(
        make_delta(
            101,
            110,
            100,
            bids=(("96", "9"), ("97", "8")),  # 96 is beyond the frontier, 97 is the frontier itself
            asks=(("104", "7"), ("105", "6")),  # 105 beyond, 104 the frontier
        )
    )
    bids, asks = known_levels(book)
    assert bids[number("97")] == number("8")
    assert number("96") not in bids
    assert asks[number("104")] == number("7")
    assert number("105") not in asks
    assert book.counters.levels_beyond_frontier == 2


def test_a_removal_beyond_the_frontier_is_not_an_unknown_removal() -> None:
    book = seeded_book(100, requested_limit=4)
    book.apply(make_delta(101, 110, 100, bids=(("90", "0"),)))
    counters = book.counters
    assert (counters.levels_beyond_frontier, counters.unknown_level_removals) == (1, 0)


def test_a_side_with_fewer_levels_than_the_limit_is_known_entirely() -> None:
    book = seeded_book(100, requested_limit=5)  # 4 levels < 5
    book.apply(make_delta(101, 110, 100, bids=(("50", "9"),), asks=(("500", "9"),)))
    bids, asks = known_levels(book)
    assert number("50") in bids
    assert number("500") in asks
    view = book.view()
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (True, True)
    assert (view.bid_frontier, view.ask_frontier) == (None, None)
    assert (view.known_depth_bps_bid, view.known_depth_bps_ask) == (None, None)
    assert book.counters.levels_beyond_frontier == 0


def test_a_side_with_exactly_the_limit_is_cut_off_and_an_unknown_limit_is_cut_off_too() -> None:
    for limit in (4, None):
        view = seeded_book(100, requested_limit=limit).view()
        assert view is not None
        assert (view.bid_frontier, view.ask_frontier) == (number("97"), number("104"))
        assert (view.complete_bid, view.complete_ask) == (False, False)


def test_the_frontier_of_a_snapshot_side_depends_on_the_limit_and_the_count() -> None:
    levels = tuple((number(price), number(1)) for price in ("100", "99", "98"))
    assert order_book._snapshot_frontier(levels, 4) is None  # fewer than the limit: known entirely
    assert order_book._snapshot_frontier(levels, 3) == number("98")  # as many as the limit: cut off
    assert order_book._snapshot_frontier(levels, 2) == number(
        "98"
    )  # (a larger side than the limit)
    assert order_book._snapshot_frontier(levels, None) == number("98")  # unknown limit: cut off
    assert order_book._snapshot_frontier((), 5) is None  # an empty side is known to be empty
    assert order_book._snapshot_frontier((), None) is None


# --- views, the touch and the cache ----------------------------------------------------------


def test_the_top_reports_the_touch_the_id_and_the_version() -> None:
    book = seeded_book(100)
    top = book.top()
    assert top is not None
    assert (top.bid, top.bid_quantity, top.ask, top.ask_quantity) == (
        number("100"),
        number("5"),
        number("101"),
        number("5"),
    )
    assert (top.last_update_id, top.version) == (100, book.version)
    with pytest.raises(dataclasses.FrozenInstanceError):
        top.bid = number("1")  # type: ignore[misc]


def test_the_view_lists_levels_best_first_and_is_immutable() -> None:
    book = seeded_book(100)
    view = book.view()
    assert view is not None
    assert view.bids == tuple((number(p), number(q)) for p, q in BASE_BIDS)
    assert view.asks == tuple((number(p), number(q)) for p, q in BASE_ASKS)
    assert (view.symbol, view.state, view.last_update_id) == (TEST_SYMBOL, BookState.SEEDED, 100)
    with pytest.raises(dataclasses.FrozenInstanceError):
        view.version = 0  # type: ignore[misc]
    assert isinstance(view.bids, tuple)


def test_a_truncated_view_reports_how_far_it_is_complete() -> None:
    view = seeded_book(100, requested_limit=10).view(2)
    assert view is not None
    assert [p for p, _ in view.bids] == [number("100"), number("99")]
    assert [p for p, _ in view.asks] == [number("101"), number("102")]
    # The book itself is complete, but this view stops at two levels.
    assert (view.complete_bid, view.complete_ask) == (False, False)
    assert (view.bid_frontier, view.ask_frontier) == (number("99"), number("102"))
    assert view.known_depth_bps_bid == pytest.approx(100.0)
    assert view.known_depth_bps_ask == pytest.approx(10_000 / 101)


def test_known_depth_in_bps_is_measured_from_the_touch() -> None:
    view = seeded_book(100, requested_limit=4).view()
    assert view is not None
    assert view.known_depth_bps_bid == pytest.approx(300.0)  # (100 - 97) / 100
    assert view.known_depth_bps_ask == pytest.approx(30_000 / 101)  # (104 - 101) / 101


def test_the_known_range_erodes_as_the_touch_moves_toward_the_frontier() -> None:
    """The snapshot range is fixed, the touch is not (LIVE 2026-10-10, BTCUSDT: 57 s of drift took
    1.3 bps off the known ask range; a one-directional move of the whole range empties a side).

    ``known_depth_bps_*`` is measured from the CURRENT touch, so it shrinks as asks are consumed at
    the touch; the other side is untouched. The hub (T12) refreshes the book as a new generation
    when this value falls under a floor, before the side is THIN: this test pins what it can read.
    """
    book = seeded_book(100, requested_limit=4)  # asks 101 .. 104, frontier 104
    before = book.view()
    assert before is not None
    assert before.known_depth_bps_ask == pytest.approx(30_000 / 101)  # (104 - 101) / 101
    removal = (("101", "0"),)  # four levels become three: still at the minimum, not THIN
    assert book.apply(make_delta(101, 110, 100, asks=removal)) is ApplyOutcome.APPLIED
    after = book.view()
    assert after is not None
    assert after.asks[0][0] == number("102")  # the touch moved toward the frontier
    assert after.ask_frontier == number("104")  # the range itself did not move
    assert after.known_depth_bps_ask == pytest.approx(20_000 / 102)  # (104 - 102) / 102
    assert before.known_depth_bps_ask is not None
    assert after.known_depth_bps_ask is not None
    assert after.known_depth_bps_ask < before.known_depth_bps_ask
    assert after.known_depth_bps_bid == before.known_depth_bps_bid  # the bid side is untouched


def test_a_view_asking_for_more_levels_than_exist_lists_all_of_them() -> None:
    book = seeded_book(100, requested_limit=10)
    view = book.view(50)
    assert view is not None
    assert len(view.bids) == 4
    assert view.complete_bid
    assert view.complete_ask


def test_a_view_that_cuts_off_exactly_one_level_is_not_complete() -> None:
    """The boundary of 'complete': a side of N+1 levels viewed with N levels has a level beyond the
    view, a side of N levels viewed with N levels has none (a complete side, limit far above)."""
    three_levels = make_snapshot(
        100,
        (("100", "5"), ("98", "4"), ("97", "3")),
        (("101", "5"), ("102", "4"), ("104", "3")),
        1000,
    )
    book = new_book()
    assert book.load_snapshot(three_levels) is SyncOutcome.SEEDED
    cut = book.view(2)
    assert cut is not None
    assert [p for p, _ in cut.bids] == [number("100"), number("98")]
    assert (cut.complete_bid, cut.complete_ask) == (False, False)  # the third level exists
    assert (cut.bid_frontier, cut.ask_frontier) == (number("98"), number("102"))
    assert cut.known_depth_bps_bid == pytest.approx(200.0)  # (100 - 98) / 100
    assert cut.known_depth_bps_ask == pytest.approx(10_000 / 101)  # (102 - 101) / 101
    for levels in (3, 4, None):  # as many levels as the side has, or more
        whole = book.view(levels)
        assert whole is not None
        assert len(whole.bids) == 3
        assert (whole.complete_bid, whole.complete_ask) == (True, True)
        assert (whole.bid_frontier, whole.ask_frontier) == (None, None)
        assert (whole.known_depth_bps_bid, whole.known_depth_bps_ask) == (None, None)
    one = book.view(1)
    assert one is not None
    assert (one.bid_frontier, one.ask_frontier) == (number("100"), number("101"))
    assert (one.complete_bid, one.complete_ask) == (False, False)
    assert (one.known_depth_bps_bid, one.known_depth_bps_ask) == (0.0, 0.0)


def test_a_view_of_a_cut_off_snapshot_keeps_the_snapshot_frontier_unless_it_cuts_deeper() -> None:
    """A side of 4 levels from a limit-4 snapshot is cut off at 97 whatever the view asks for;
    a view of 3 levels cuts it earlier (98), and a view of 4 or more does not move the frontier."""
    book = seeded_book(100, requested_limit=4)
    for levels, frontier in ((3, "98"), (4, "97"), (5, "97"), (None, "97")):
        view = book.view(levels)
        assert view is not None
        assert view.bid_frontier == number(frontier), levels
        assert view.complete_bid is False


def test_a_view_needs_a_positive_level_count() -> None:
    book = seeded_book(100)
    for levels in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="levels"):
            book.view(levels)  # type: ignore[arg-type]


def test_views_are_cached_per_version_and_per_level_count(monkeypatch: pytest.MonkeyPatch) -> None:
    builds: list[int | None] = []
    original = LocalOrderBook._build_view

    def counting(self: LocalOrderBook, levels: int | None, last_update_id: int) -> Any:
        builds.append(levels)
        return original(self, levels, last_update_id)

    monkeypatch.setattr(LocalOrderBook, "_build_view", counting)
    book = synced_book(110)
    first = book.view(3)
    assert book.view(3) is first
    assert book.view(2) is not first
    assert book.view() is not first
    assert builds == [3, 2, None]
    book.apply(make_delta(111, 120, 110, bids=(("100", "9"),)))
    renewed = book.view(3)
    assert renewed is not first
    assert renewed is not None
    assert renewed.bids[0] == (number("100"), number("9"))
    assert first is not None
    assert first.bids[0] == (number("100"), number("5"))  # the old view is frozen
    assert book.view(3) is renewed


def test_the_version_moves_on_every_change_and_never_goes_back() -> None:
    book = new_book()
    versions = [book.version]
    book.load_snapshot(base_snapshot(100))
    versions.append(book.version)
    book.apply(make_delta(101, 110, 100))
    versions.append(book.version)
    book.apply(make_delta(111, 120, 110))
    versions.append(book.version)
    book.reset()
    versions.append(book.version)
    assert versions == sorted(set(versions))


def test_counters_are_a_copy() -> None:
    book = synced_book(110)
    copy = book.counters
    copy.events_applied = 999
    assert book.counters.events_applied == 1


def test_a_chinese_named_symbol_works_end_to_end() -> None:
    book = LocalOrderBook(CHINESE_SYMBOL, 10, 3)
    book.load_snapshot(base_snapshot(100))
    outcome = book.apply(make_delta(101, 110, 100, symbol=CHINESE_SYMBOL))
    assert outcome is ApplyOutcome.APPLIED
    assert book.symbol == CHINESE_SYMBOL


def test_ids_at_the_edge_of_int64_are_handled() -> None:
    top = MAX_UPDATE_ID
    book = new_book()
    book.load_snapshot(make_snapshot(top - 10, BASE_BIDS, BASE_ASKS))
    assert book.apply(make_delta(top - 5, top, top - 10)) is ApplyOutcome.APPLIED
    assert book.last_update_id == top
    assert book.apply(make_delta(top - 5, top, top - 10)) is ApplyOutcome.IGNORED_OLD


# --- depth_within -------------------------------------------------------------------------------


def _view(limit: int | None) -> order_book.BookView:
    view = seeded_book(100, requested_limit=limit).view()
    assert view is not None
    return view


@pytest.mark.parametrize(
    ("bps", "quantity", "notional"),
    [
        (0, "5", "500"),  # the touch level alone
        (99, "5", "500"),  # the edge is 99.01: only the touch
        (100, "9", "896"),  # edge 99.00 exactly: the level AT the edge counts
        (199, "9", "896"),
        (200, "12", "1190"),  # edge 98.00: 500 + 396 + 294
        (300, "14", "1384"),  # edge 97.00: everything
    ],
)
def test_depth_within_on_the_bid_side(bps: int, quantity: str, notional: str) -> None:
    band = depth_within(_view(10), BookSide.BID, bps)
    assert (band.quantity, band.notional) == (number(quantity), number(notional))


@pytest.mark.parametrize(
    ("bps", "quantity", "notional"),
    [
        (0, "5", "505"),
        (99, "5", "505"),  # edge 101 * 1.0099 = 101.9999: the 102 level is just out
        (100, "9", "913"),  # edge 102.01: 505 + 408
        (300, "14", "1430"),  # edge 104.03: everything
    ],
)
def test_depth_within_on_the_ask_side(bps: int, quantity: str, notional: str) -> None:
    band = depth_within(_view(10), BookSide.ASK, bps)
    assert (band.quantity, band.notional) == (number(quantity), number(notional))


def test_depth_within_accepts_a_decimal_band() -> None:
    band = depth_within(_view(10), BookSide.BID, Decimal(100))
    assert band.quantity == number("9")


def test_depth_within_is_complete_only_inside_the_known_range() -> None:
    view = _view(4)  # frontier 97 (bids), 104 (asks)
    assert depth_within(view, BookSide.BID, 300).complete  # edge 97.00 equals the frontier
    assert not depth_within(view, BookSide.BID, 301).complete
    assert depth_within(view, BookSide.BID, 100).complete
    # The ask side reaches 104 = 101 * (1 + 297.03 bps): 297 bps is inside, 298 bps is not.
    assert depth_within(view, BookSide.ASK, 297).complete
    assert not depth_within(view, BookSide.ASK, 298).complete


def test_depth_within_is_always_complete_on_a_side_known_entirely() -> None:
    view = _view(10)
    for side in (BookSide.BID, BookSide.ASK):
        assert depth_within(view, side, 10_000).complete


def test_the_ask_edge_that_lands_exactly_on_the_frontier_is_complete() -> None:
    wide = make_snapshot(
        100,
        (("1000", "1"), ("990", "1"), ("980", "1")),
        (("1010", "1"), ("1050", "1"), ("1111", "1")),
        3,
    )
    book = new_book()
    book.load_snapshot(wide)
    view = book.view()
    assert view is not None
    assert view.ask_frontier == number("1111")
    assert depth_within(view, BookSide.ASK, 1000).complete  # 1010 * 1.1 = 1111 exactly
    assert not depth_within(view, BookSide.ASK, 1001).complete
    assert depth_within(view, BookSide.BID, 200).complete  # 1000 * 0.98 = 980 exactly
    assert not depth_within(view, BookSide.BID, 201).complete


def test_depth_within_on_a_truncated_view_is_censored_at_its_last_level() -> None:
    view = seeded_book(100, requested_limit=10).view(2)
    assert view is not None
    assert depth_within(view, BookSide.BID, 100).complete  # edge 99 = the last listed level
    assert not depth_within(view, BookSide.BID, 150).complete


@pytest.mark.parametrize("bps", [-1, 10_001, Decimal("NaN"), Decimal("-0.5"), Decimal("Infinity")])
def test_depth_within_refuses_a_band_out_of_range(bps: Decimal | int) -> None:
    with pytest.raises(ValueError, match="bps"):
        depth_within(_view(10), BookSide.BID, bps)


@pytest.mark.parametrize("bps", [1.5, True, "10", None])
def test_depth_within_refuses_a_band_that_is_not_exact(bps: Any) -> None:
    with pytest.raises(TypeError, match="bps"):
        depth_within(_view(10), BookSide.BID, bps)


# --- walk_book ------------------------------------------------------------------------------------


def test_walking_inside_the_first_level_pays_the_touch_price() -> None:
    result = walk_book(_view(10), BookSide.ASK, Decimal(300))
    assert result.complete
    assert not result.censored
    assert result.filled_notional == 300
    assert result.avg_price is not None
    assert abs(result.avg_price - number("101")) < TOLERANCE
    assert abs(result.filled_quantity - Decimal(300) / Decimal(101)) < TOLERANCE


def test_walking_exactly_one_level_is_complete() -> None:
    result = walk_book(_view(10), BookSide.ASK, Decimal(505))
    assert (result.complete, result.filled_quantity, result.avg_price) == (
        True,
        number("5"),
        number("101"),
    )


def test_walking_across_levels_takes_the_last_one_partly() -> None:
    # 505 (101 x 5) + 408 (102 x 4) = 913, then 87 of the 103 level: 87 / 103 units.
    result = walk_book(_view(10), BookSide.ASK, Decimal(1000))
    assert result.complete
    assert result.filled_notional == 1000
    expected_quantity = Decimal(9) + Decimal(87) / Decimal(103)
    assert abs(result.filled_quantity - expected_quantity) < TOLERANCE
    assert result.avg_price is not None
    assert abs(result.avg_price * result.filled_quantity - 1000) < TOLERANCE
    assert number("101") < result.avg_price < number("103")


def test_walking_the_bid_side_sells_into_the_bids() -> None:
    result = walk_book(_view(10), BookSide.BID, Decimal(896))  # 500 + 396 = the first two levels
    assert result.complete
    assert result.filled_quantity == 9
    assert result.avg_price is not None
    assert result.avg_price < number("100")


def test_walking_more_than_a_complete_side_holds_is_a_real_shortage() -> None:
    result = walk_book(_view(10), BookSide.ASK, Decimal(5000))
    assert (result.complete, result.censored) == (False, False)
    assert result.filled_notional == 1430
    assert result.filled_quantity == 14


def test_walking_past_the_frontier_of_a_censored_side_is_censored_not_a_shortage() -> None:
    result = walk_book(_view(4), BookSide.ASK, Decimal(5000))
    assert (result.complete, result.censored) == (False, True)
    assert result.filled_notional == 1430


def test_walking_an_exactly_consumed_censored_side_is_still_complete() -> None:
    result = walk_book(_view(4), BookSide.ASK, Decimal(1430))
    assert result.complete
    assert not result.censored


@pytest.mark.parametrize("notional", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def test_walk_book_refuses_a_notional_that_cannot_be_filled(notional: Decimal) -> None:
    with pytest.raises(ValueError, match="notional"):
        walk_book(_view(10), BookSide.ASK, notional)


@pytest.mark.parametrize("notional", [100.0, 100, "100", None])
def test_walk_book_refuses_a_notional_that_is_not_a_decimal(notional: Any) -> None:
    with pytest.raises(ValueError, match="notional"):
        walk_book(_view(10), BookSide.ASK, notional)


# --- performance by counting, not by timing ---------------------------------------------------


class CountingDecimal(Decimal):
    """A Decimal that counts its comparisons, to show that no price lookup scans the book."""

    comparisons = 0

    def __lt__(self, other: Any) -> bool:
        CountingDecimal.comparisons += 1
        return super().__lt__(other)

    def __le__(self, other: Any) -> bool:
        CountingDecimal.comparisons += 1
        return super().__le__(other)

    def __gt__(self, other: Any) -> bool:
        CountingDecimal.comparisons += 1
        return super().__gt__(other)

    def __ge__(self, other: Any) -> bool:
        CountingDecimal.comparisons += 1
        return super().__ge__(other)

    def __eq__(self, other: object) -> bool:
        CountingDecimal.comparisons += 1
        return super().__eq__(other)

    __hash__ = Decimal.__hash__


def test_applying_events_to_a_deep_book_never_scans_it() -> None:
    depth = 1_000
    levels_per_event = 5
    events = 200
    scan_cost = depth  # one pass over one side to find a best price

    bids = tuple((CountingDecimal(10_000 - i), Decimal(1)) for i in range(depth))
    asks = tuple((CountingDecimal(10_001 + i), Decimal(1)) for i in range(depth))
    book = LocalOrderBook(TEST_SYMBOL, 10, 3)
    book.load_snapshot(DepthSnapshot(1, 1, 1, bids, asks, depth))
    last_id = 1
    CountingDecimal.comparisons = 0
    for index in range(events):
        touched = tuple(
            (CountingDecimal(10_000 - (index * 7 + step * 131) % depth), Decimal(index % 9))
            for step in range(levels_per_event)
        )
        # dedupe the prices of one event
        unique = tuple(dict(touched).items())
        delta = DepthDelta(TEST_SYMBOL, last_id + 1, last_id + 3, last_id, 1, 1, unique, ())
        assert book.apply(delta) in {ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD}
        last_id += 3
    per_event = CountingDecimal.comparisons / events
    assert per_event < scan_cost / 4, per_event  # a scan alone would cost 1000 per event
    assert book.top() is not None


# --- the module itself ---------------------------------------------------------------------------


def test_the_module_imports_only_the_standard_library_and_the_exchange_model_bounds() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported == {
        "bisect",
        "dataclasses",
        "collections",
        "decimal",
        "enum",
        "typing",
        "trader_domain.exchange_models",
    }


def test_the_module_does_no_io_reads_no_clock_and_has_no_asyncio() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    forbidden = {"open", "print", "input", "asyncio", "time", "datetime", "socket", "sleep", "os"}
    assert (names | attributes) & forbidden == set()


def test_no_price_quantity_or_notional_is_a_float() -> None:
    """Only the distance in basis points (a ratio) is a float; money is Decimal (GL 0.5)."""
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    floats: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if "float" in ast.unparse(node.annotation):
                floats.add(node.target.id)
        elif isinstance(node, ast.FunctionDef):
            if node.returns is not None and "float" in ast.unparse(node.returns):
                floats.add(node.name + "()")
            floats.update(
                arg.arg
                for arg in node.args.args + node.args.kwonlyargs
                if arg.annotation is not None and "float" in ast.unparse(arg.annotation)
            )
    assert floats == {"known_depth_bps_bid", "known_depth_bps_ask", "_distance_bps()"}


def test_the_module_docstring_names_the_owner_document_and_the_phase() -> None:
    doc = order_book.__doc__
    assert doc is not None
    assert "Owner document:" in doc
    assert "Filled in: Phase 3" in doc


def test_the_vocabulary_is_exactly_the_one_of_the_plan() -> None:
    assert [state.name for state in BookState] == [
        "EMPTY",
        "BUFFERING",
        "SEEDED",
        "SYNCED",
        "DESYNC",
        "STALE_SNAPSHOT",
        "RESYNC_LIMITED",
    ]
    assert {outcome.name for outcome in ApplyOutcome} == {
        "APPLIED",
        "IGNORED_OLD",
        "GAP",
        "CROSSED",
        "INVALID",
        "NOT_SYNCED",
        "THIN",
    }
    assert {outcome.name for outcome in SyncOutcome} == {
        "SYNCED",
        "SEEDED",
        "NEEDS_NEW_SNAPSHOT",
        "GAP",
        "INVALID",
    }


def test_no_book_state_is_shared_between_books() -> None:
    first, second = seeded_book(100), seeded_book(100)
    first.apply(make_delta(101, 110, 100, bids=(("100", "9"),)))
    other = second.top()
    assert other is not None
    assert other.bid_quantity == number("5")
