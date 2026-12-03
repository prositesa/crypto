"""The join record of a local order book: how the snapshot met the events (Phase 3, task T17).

``LocalOrderBook.last_join`` is a record for the displays (``market book``). It states the facts of
the synchronisation rule of decision D2: the snapshot id, the events held and dropped as old, the
first event that was tried, the rule that matched (``U <= L <= u`` or ``pu == L``) and what the
join became. The seven captured sequences of ``tests/unit/domain/data`` give the rule of each case;
small tables give the paths no capture reaches (a stale snapshot, a SEEDED book that joins later,
a gap, a reset). The book never reads the record: a book with the record removed behaves the same.
"""

import dataclasses

import pytest

from tests.unit.domain.order_book_support import (
    CASE_NAMES,
    base_snapshot,
    load_case,
    make_delta,
    new_book,
    seeded_book,
)
from trader_domain.order_book import (
    ApplyOutcome,
    BookJoin,
    BookState,
    JoinRule,
    LocalOrderBook,
    SyncOutcome,
    join_rule,
)

BUFFER = 1_000
MIN_LEVELS = 10
EXPECTED_RULE = {
    "btcusdt_straddle": JoinRule.STRADDLE,
    "btcusdt_261225_equal_end": JoinRule.STRADDLE,
    "xauusdt_chain": JoinRule.STRADDLE,
    "nvdausdt_equal_end": JoinRule.STRADDLE,
    "naverusdt_single_id": JoinRule.STRADDLE,
    "btcusd_perp_coinm": JoinRule.STRADDLE,
    "lgelectronicsusdt_prev_id": JoinRule.SUCCESSOR,
}


# --- the rule function ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "last", "prev", "snapshot", "expected"),
    [
        (90, 110, 80, 100, JoinRule.STRADDLE),  # U < L < u
        (100, 110, 90, 100, JoinRule.STRADDLE),  # U == L
        (90, 100, 80, 100, JoinRule.STRADDLE),  # u == L
        (100, 100, 90, 100, JoinRule.STRADDLE),  # U == u == L
        (101, 110, 100, 100, JoinRule.SUCCESSOR),  # no event covers L, pu == L
        (102, 110, 101, 100, None),  # U == L + 1 is the Spot rule: not a join
        (111, 120, 105, 100, None),  # the snapshot is older than the event
        (80, 99, 70, 100, None),  # the event is older than the snapshot
    ],
)
def test_the_rule_of_a_join_is_one_of_the_two_futures_conditions_or_none(
    first: int, last: int, prev: int, snapshot: int, expected: JoinRule | None
) -> None:
    delta = make_delta(first, last, prev)
    assert join_rule(delta, snapshot) is expected


def test_the_rule_names_are_the_two_conditions() -> None:
    assert [rule.value for rule in JoinRule] == ["STRADDLE", "SUCCESSOR"]


# --- the captured sequences -----------------------------------------------------------------------


def replay(name: str) -> tuple[LocalOrderBook, BookJoin]:
    """Buffer the events that arrived before the snapshot, load it, then apply the rest."""
    case = load_case(name)
    book = LocalOrderBook(case.symbol, BUFFER, MIN_LEVELS)
    before = case.snapshot_after
    for delta in case.deltas[:before]:
        book.buffer(delta)
    outcome = book.load_snapshot(case.snapshot)
    join = book.last_join
    assert join is not None
    if outcome is SyncOutcome.SEEDED:
        for delta in case.deltas[before:]:
            assert book.apply(delta) in {ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD}
            if book.state is BookState.SYNCED:
                break
        join = book.last_join
        assert join is not None
    return book, join


@pytest.mark.parametrize("name", CASE_NAMES)
def test_every_captured_sequence_records_the_rule_that_joined_it(name: str) -> None:
    case = load_case(name)
    book, join = replay(name)
    assert book.state is BookState.SYNCED
    assert join.outcome is SyncOutcome.SYNCED
    assert join.snapshot_id == case.snapshot_id
    assert join.rule is EXPECTED_RULE[name]


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_joining_event_of_the_record_is_the_first_event_that_meets_the_rule(name: str) -> None:
    case = load_case(name)
    _, join = replay(name)
    survivors = [d for d in case.deltas if d.last_id >= case.snapshot_id]
    joining = next(d for d in survivors if join_rule(d, case.snapshot_id) is not None)
    assert (join.first_id, join.last_id, join.prev_id) == (
        joining.first_id,
        joining.last_id,
        joining.prev_id,
    )
    assert join.rule is join_rule(joining, case.snapshot_id)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_events_held_and_dropped_are_counted_from_the_buffer(name: str) -> None:
    case = load_case(name)
    before = case.deltas[: case.snapshot_after]
    _, join = replay(name)
    if case.snapshot_after == 0:
        assert (join.buffered, join.dropped_old) == (0, 0)
    else:
        assert join.buffered == len(before)
        assert join.dropped_old == sum(1 for d in before if d.last_id < case.snapshot_id)


def test_the_successor_rule_is_the_one_of_the_quiet_symbol_and_the_other_cases_straddle() -> None:
    rules = {name: replay(name)[1].rule for name in CASE_NAMES}
    assert rules["lgelectronicsusdt_prev_id"] is JoinRule.SUCCESSOR
    assert [name for name, rule in rules.items() if rule is JoinRule.SUCCESSOR] == [
        "lgelectronicsusdt_prev_id"
    ]


# --- small tables ---------------------------------------------------------------------------------


def test_events_before_the_snapshot_that_end_below_it_are_dropped_and_counted() -> None:
    book = new_book()
    for first, last, prev in ((80, 85, 70), (86, 95, 85), (96, 110, 95), (111, 120, 110)):
        book.buffer(make_delta(first, last, prev))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.SYNCED
    join = book.last_join
    assert join == BookJoin(
        snapshot_id=100,
        buffered=4,
        dropped_old=2,
        first_id=96,
        last_id=110,
        prev_id=95,
        rule=JoinRule.STRADDLE,
        replayed=1,
        outcome=SyncOutcome.SYNCED,
    )


def test_a_snapshot_older_than_the_first_event_is_recorded_without_a_rule() -> None:
    book = new_book()
    book.buffer(make_delta(120, 130, 110))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    join = book.last_join
    assert join is not None
    assert join.rule is None
    assert join.outcome is SyncOutcome.NEEDS_NEW_SNAPSHOT
    assert (join.first_id, join.last_id, join.prev_id) == (120, 130, 110)
    assert (join.buffered, join.dropped_old, join.replayed) == (1, 0, 0)
    assert book.state is BookState.STALE_SNAPSHOT


def test_a_newer_snapshot_replaces_the_record_of_the_stale_one() -> None:
    book = new_book()
    book.buffer(make_delta(120, 130, 110))
    book.load_snapshot(base_snapshot(100))
    assert book.load_snapshot(base_snapshot(125)) is SyncOutcome.SYNCED
    join = book.last_join
    assert join is not None
    assert (join.snapshot_id, join.rule, join.outcome) == (
        125,
        JoinRule.STRADDLE,
        SyncOutcome.SYNCED,
    )


def test_a_seeded_book_records_no_event_until_the_first_event_joins_it() -> None:
    book = seeded_book(100)
    waiting = book.last_join
    assert waiting is not None
    assert (waiting.rule, waiting.first_id, waiting.outcome) == (None, None, SyncOutcome.SEEDED)
    assert (waiting.buffered, waiting.dropped_old, waiting.replayed) == (0, 0, 0)
    assert book.apply(make_delta(40, 60, 30)) is ApplyOutcome.IGNORED_OLD
    assert book.last_join == waiting  # an old event changes nothing
    assert book.apply(make_delta(101, 105, 100, bids=(("100", "6"),))) is ApplyOutcome.APPLIED
    joined = book.last_join
    assert joined is not None
    assert joined.rule is JoinRule.SUCCESSOR
    assert (joined.first_id, joined.last_id, joined.prev_id) == (101, 105, 100)
    assert joined.outcome is SyncOutcome.SYNCED
    assert joined.snapshot_id == 100


def test_a_seeded_book_joined_by_an_event_that_straddles_records_the_straddle() -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(95, 105, 90)) is ApplyOutcome.APPLIED
    join = book.last_join
    assert join is not None
    assert join.rule is JoinRule.STRADDLE


def test_a_seeded_book_whose_first_event_does_not_join_records_the_gap() -> None:
    book = seeded_book(100)
    assert book.apply(make_delta(120, 130, 110)) is ApplyOutcome.GAP
    join = book.last_join
    assert join is not None
    assert join.rule is None
    assert join.outcome is SyncOutcome.GAP
    assert (join.first_id, join.last_id, join.prev_id) == (120, 130, 110)
    assert book.state is BookState.DESYNC


def test_a_chain_break_inside_the_buffer_ends_the_record_as_a_gap_with_the_rule_of_the_first() -> (
    None
):
    book = new_book()
    book.buffer(make_delta(90, 110, 80))
    book.buffer(make_delta(120, 130, 115))  # pu 115 is not 110
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.GAP
    join = book.last_join
    assert join is not None
    assert join.rule is JoinRule.STRADDLE
    assert join.outcome is SyncOutcome.GAP
    assert join.replayed == 0


def test_a_thin_snapshot_is_recorded_as_invalid_without_a_rule() -> None:
    book = LocalOrderBook("TESTUSDT", BUFFER, 10)  # the small book has four levels a side
    book.buffer(make_delta(90, 110, 80))
    assert book.load_snapshot(base_snapshot(100)) is SyncOutcome.INVALID
    join = book.last_join
    assert join is not None
    assert join.rule is None
    assert join.outcome is SyncOutcome.INVALID


def test_a_refused_snapshot_leaves_the_record_of_the_one_that_was_taken() -> None:
    book = seeded_book(100)
    before = book.last_join
    assert book.load_snapshot(base_snapshot(200)) is SyncOutcome.INVALID  # SEEDED refuses it
    assert book.last_join == before


def test_a_reset_forgets_the_record_and_a_new_book_has_none() -> None:
    assert new_book().last_join is None
    book = seeded_book(100)
    assert book.last_join is not None
    book.reset()
    assert book.last_join is None


def test_a_desync_keeps_the_record_for_the_diagnosis() -> None:
    book = seeded_book(100)
    book.apply(make_delta(95, 105, 90))
    book.mark_desync("test")
    assert book.last_join is not None


def test_the_record_is_immutable() -> None:
    join = seeded_book(100).last_join
    assert join is not None
    with pytest.raises(dataclasses.FrozenInstanceError):
        join.rule = JoinRule.STRADDLE  # type: ignore[misc]


def test_the_record_does_not_change_what_the_book_does() -> None:
    plain = seeded_book(100)
    plain._last_join = None
    traced = seeded_book(100)
    event = make_delta(101, 105, 100, bids=(("100", "6"),))
    assert plain.apply(event) is traced.apply(event)
    assert plain.top() == traced.top()
    assert plain.state is traced.state
