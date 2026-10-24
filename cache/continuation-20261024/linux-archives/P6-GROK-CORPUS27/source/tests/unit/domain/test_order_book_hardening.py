"""The second line of defence, the caps as literals and the counters that no test read (T19).

Hand-offs H2-F2 and H2-F4 and the survivors of the mutation sweeps (M-9, M-10) of the Phase 3
reviews. ``LocalOrderBook`` must refuse an event or a snapshot that was built AROUND its
constructor (``object.__setattr__``): before this task it checked the symbol and the levels only, so
an event with ``U > u`` or ``pu >= U`` was applied. The caps are asserted with the numbers, not the
names, so a changed constant fails here. Each counter is asserted after a scenario that uses it.
"""

from decimal import Decimal

import pytest

from tests.unit.domain.order_book_support import (
    BASE_ASKS,
    BASE_BIDS,
    base_snapshot,
    make_delta,
    make_snapshot,
    new_book,
    seeded_book,
    state_of,
)
from trader_domain.order_book import (
    MAX_LEVELS_PER_SIDE,
    MAX_UPDATE_ID,
    ApplyOutcome,
    BookSide,
    BookState,
    BookView,
    DepthDelta,
    DepthSnapshot,
    SyncOutcome,
    depth_within,
)

# --- the caps, as numbers ------------------------------------------------------------------------


def test_the_caps_are_the_documented_numbers() -> None:
    assert MAX_UPDATE_ID == 2**63 - 1
    assert MAX_LEVELS_PER_SIDE == 5_000


def test_an_update_id_of_2_63_minus_1_is_accepted_and_2_63_is_refused() -> None:
    top = 2**63 - 1
    assert make_delta(top - 1, top, top - 2).last_id == top
    assert base_snapshot(top).last_update_id == top
    with pytest.raises(ValueError, match="last_id"):
        DepthDelta("TESTUSDT", 2**63 - 1, 2**63, 1, 1, 1, (), ())
    with pytest.raises(ValueError, match="first_id"):
        DepthDelta("TESTUSDT", 2**63, 2**63 - 1, 1, 1, 1, (), ())
    with pytest.raises(ValueError, match="prev_id"):
        DepthDelta("TESTUSDT", 2**63 - 1, 2**63 - 1, 2**63, 1, 1, (), ())
    with pytest.raises(ValueError, match="last_update_id"):
        DepthSnapshot(2**63, 1, 1, (), ())


def levels(count: int, start: int, step: int) -> tuple[tuple[str, str], ...]:
    return tuple((str(start + step * index), "1") for index in range(count))


def test_5000_levels_a_side_are_accepted_in_an_event_and_a_snapshot_and_5001_are_refused() -> None:
    cap = 5_000
    delta = make_delta(10, 11, 9, bids=levels(cap, 1, 1), asks=levels(cap, 10_000, 1))
    assert (len(delta.bids), len(delta.asks)) == (cap, cap)
    snapshot = make_snapshot(10, levels(cap, cap, -1), levels(cap, 10_000, 1))
    assert (len(snapshot.bids), len(snapshot.asks)) == (cap, cap)
    with pytest.raises(ValueError, match="more than 5000 levels"):
        make_delta(10, 11, 9, bids=levels(cap + 1, 1, 1))
    with pytest.raises(ValueError, match="more than 5000 levels"):
        make_delta(10, 11, 9, asks=levels(cap + 1, 10_000, 1))
    with pytest.raises(ValueError, match="more than 5000 levels"):
        make_snapshot(10, levels(cap + 1, cap + 1, -1), ())
    with pytest.raises(ValueError, match="more than 5000 levels"):
        make_snapshot(10, (), levels(cap + 1, 10_000, 1))


# --- the second line of defence (H2-F2) ---------------------------------------------------------


def forged(delta: DepthDelta, **fields: object) -> DepthDelta:
    """A copy of ``delta`` whose fields were set around the constructor."""
    clone = make_delta(delta.first_id, delta.last_id, delta.prev_id, symbol=delta.symbol)
    for name, value in fields.items():
        object.__setattr__(clone, name, value)
    return clone


FORGERIES = [
    ("first id above last id", {"first_id": 200, "last_id": 150, "prev_id": 100}),
    ("prev id at first id", {"first_id": 101, "last_id": 102, "prev_id": 101}),
    ("prev id above first id", {"first_id": 101, "last_id": 102, "prev_id": 150}),
    ("negative id", {"first_id": -1, "last_id": 102, "prev_id": -2}),
    ("id beyond the bound", {"first_id": 101, "last_id": 2**63, "prev_id": 100}),
    ("bool id", {"first_id": True, "last_id": 102, "prev_id": 0}),
    ("negative time", {"event_ms": -1}),
    ("float time", {"tx_ms": 1.5}),
]


@pytest.mark.parametrize(
    "changes", [case[1] for case in FORGERIES], ids=[case[0] for case in FORGERIES]
)
def test_a_forged_event_is_refused_by_a_synced_book_and_changes_nothing(
    changes: dict[str, object],
) -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(101, 101, 100, bids=(("100", "9"),))) is ApplyOutcome.APPLIED
    before = book.top()
    bad = forged(make_delta(102, 102, 101), **changes)
    assert book.apply(bad) is ApplyOutcome.INVALID
    assert state_of(book) is BookState.DESYNC
    assert book.top() is None
    assert before is not None
    assert book.counters.invalid_events == 1
    assert book.last_anomaly is not None


@pytest.mark.parametrize(
    "changes", [case[1] for case in FORGERIES], ids=[case[0] for case in FORGERIES]
)
def test_a_forged_event_is_refused_by_a_seeded_book(changes: dict[str, object]) -> None:
    book = seeded_book(100)
    bad = forged(make_delta(101, 101, 99), **changes)
    assert book.apply(bad) is ApplyOutcome.INVALID
    assert state_of(book) is BookState.DESYNC


@pytest.mark.parametrize(
    "changes", [case[1] for case in FORGERIES], ids=[case[0] for case in FORGERIES]
)
def test_a_forged_event_is_refused_when_it_is_buffered(changes: dict[str, object]) -> None:
    book = new_book()
    assert book.buffer(forged(make_delta(90, 99, 80), **changes)) is BookState.DESYNC
    assert book.counters.invalid_events == 1


def test_an_event_that_is_a_genuine_event_is_still_accepted() -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(100, 105, 90)) is ApplyOutcome.APPLIED
    assert state_of(book) is BookState.SYNCED


SNAPSHOT_FORGERIES = [
    ("id beyond the bound", {"last_update_id": 2**63}),
    ("negative id", {"last_update_id": -1}),
    ("bool id", {"last_update_id": True}),
    ("negative time", {"event_ms": -5}),
    ("zero limit", {"requested_limit": 0}),
    ("limit above the level bound", {"requested_limit": 5_001}),
    ("more levels than the limit", {"requested_limit": 3}),
    (
        "bids in the wrong order",
        {"bids": ((Decimal(97), Decimal(1)), (Decimal(98), Decimal(1)))},
    ),
]


@pytest.mark.parametrize(
    "changes",
    [case[1] for case in SNAPSHOT_FORGERIES],
    ids=[case[0] for case in SNAPSHOT_FORGERIES],
)
def test_a_forged_snapshot_is_refused_and_the_book_goes_to_desync(
    changes: dict[str, object],
) -> None:
    snapshot = base_snapshot(100)
    for name, value in changes.items():
        object.__setattr__(snapshot, name, value)
    assert snapshot.fault() is not None
    book = new_book()
    assert book.load_snapshot(snapshot) is SyncOutcome.INVALID
    assert state_of(book) is BookState.DESYNC
    assert book.counters.invalid_snapshots == 1
    assert book.counters.snapshots_loaded == 0


def test_a_good_snapshot_has_no_fault_and_a_constructor_refusal_uses_the_same_text() -> None:
    assert base_snapshot(100).fault() is None
    with pytest.raises(ValueError, match="requested_limit") as caught:
        DepthSnapshot(1, 1, 1, (), (), requested_limit=0)
    probe = base_snapshot(100)
    object.__setattr__(probe, "requested_limit", 0)
    assert probe.fault() == str(caught.value)


# --- counters that no test read (M-10) ----------------------------------------------------------


def test_the_removal_of_an_unknown_level_is_counted_on_each_side() -> None:
    book = seeded_book(100, requested_limit=1000)  # complete sides: no frontier hides the removal
    assert book.apply(make_delta(101, 101, 100, bids=(("50", "0"),))) is ApplyOutcome.APPLIED
    assert book.counters.unknown_level_removals == 1
    assert book.apply(make_delta(102, 102, 101, asks=(("500", "0"),))) is ApplyOutcome.APPLIED
    assert book.counters.unknown_level_removals == 2  # the ask side counts too
    both = make_delta(103, 103, 102, bids=(("49", "0"),), asks=(("501", "0"),))
    assert book.apply(both) is ApplyOutcome.APPLIED
    assert book.counters.unknown_level_removals == 4
    assert book.apply(make_delta(104, 104, 103, bids=(("100", "0"),))) is ApplyOutcome.APPLIED
    assert book.counters.unknown_level_removals == 4  # a known level is not an unknown removal


def test_one_snapshot_is_counted_once() -> None:
    book = new_book()
    assert book.counters.snapshots_loaded == 0
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SEEDED
    assert book.counters.snapshots_loaded == 1


def test_the_buffer_high_water_mark_is_a_running_maximum_that_survives_a_shrinking_buffer() -> None:
    book = new_book()
    for number in range(4):
        book.buffer(make_delta(10 * number + 1, 10 * number + 5, 10 * number))
    assert (book.buffered_events, book.counters.buffer_high_water) == (4, 4)
    # a snapshot at 30 drops the three events that end below it: the buffer shrinks to one event
    assert book.load_snapshot(base_snapshot(30)) is SyncOutcome.SYNCED
    assert book.counters.buffer_high_water == 4
    book.reset()
    book.buffer(make_delta(1, 2, 0))
    assert book.counters.buffer_high_water == 4  # one event now, the mark stays


def test_a_withheld_book_holds_no_buffered_event() -> None:
    book = new_book()
    book.buffer(make_delta(1, 5, 0))
    book.buffer(make_delta(6, 9, 5))
    assert book.buffered_events == 2
    book.mark_resync_limited()
    assert state_of(book) is BookState.RESYNC_LIMITED
    assert book.buffered_events == 0
    assert book.counters.resync_limited == 1


def hand_built_view(
    bids: tuple[tuple[Decimal, Decimal], ...], bid_frontier: Decimal | None
) -> BookView:
    return BookView(
        symbol="TESTUSDT",
        version=1,
        last_update_id=1,
        state=BookState.SYNCED,
        bids=bids,
        asks=(),
        bid_frontier=bid_frontier,
        ask_frontier=None,
        known_depth_bps_bid=None,
        known_depth_bps_ask=None,
        complete_bid=bid_frontier is None,
        complete_ask=True,
    )


def test_a_band_on_a_side_without_levels_is_complete_only_when_nothing_lies_beyond() -> None:
    whole = depth_within(hand_built_view((), None), BookSide.BID, 10)
    assert (whole.quantity, whole.notional, whole.complete) == (Decimal(0), Decimal(0), True)
    cut_off = depth_within(hand_built_view((), Decimal(90)), BookSide.BID, 10)
    assert (cut_off.quantity, cut_off.notional, cut_off.complete) == (Decimal(0), Decimal(0), False)
    empty_asks = depth_within(hand_built_view((), None), BookSide.ASK, 10)
    assert empty_asks.complete is True


def test_the_base_book_constants_still_describe_four_levels_a_side() -> None:
    assert (len(BASE_BIDS), len(BASE_ASKS)) == (4, 4)
