"""The book synchroniser, synchronous core (task T12): building, keeping and withdrawing books.

Everything runs on a manual clock with no task: a test feeds depth events and book tops as the
ingest path would, asks ``poll`` what is due and answers the snapshot requests itself. The rules
checked are the ones of the plan: the snapshot is requested only when the link is live AND an event
is buffered (or after five quiet seconds), events that arrive before the response stay buffered, a
snapshot older than the buffer is fetched again, a break withdraws the book and the policy rations
the rebuild.
"""

from decimal import Decimal

import pytest

from tests.unit.marketdata.bookkit import (
    ASKS,
    BIDS,
    BTC,
    COIN,
    COIN_PUBLIC,
    ETH,
    PUBLIC,
    SyncWorld,
    failed,
    make_sync_world,
    ok,
    single_world,
    snapshot,
)
from tests.unit.marketdata.support import S
from trader.marketdata.book_sync import (
    ABANDON_FACTOR,
    FETCH_BACKOFF_MAX_NS,
    MAX_BUFFER_EVENTS,
    MAX_CONSECUTIVE_IGNORED,
    MAX_SNAPSHOT_ATTEMPTS,
    QUIET_SEED_NS,
    BookTarget,
    SyncReason,
)
from trader.marketdata.link import LinkFailure, LinkFailureKind
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import BookFacts, DataState, evaluate_book
from trader_domain.order_book import BookState


def state_of(world: SyncWorld, symbol: str = BTC) -> BookState:
    facts = world.sync.facts(symbol, world.now)
    assert facts is not None
    return facts.state


def facts_of(world: SyncWorld, symbol: str = BTC) -> BookFacts:
    facts = world.sync.facts(symbol, world.now)
    assert facts is not None
    return facts


def store_state(world: SyncWorld, symbol: str = BTC) -> BookState:
    snapshot_ = world.world.store.snapshot(symbol)
    assert snapshot_ is not None
    return snapshot_.book_state


def synced(**overrides: object) -> SyncWorld:
    """A world whose only book, BTCUSDT, is SYNCED (no other book asks for a snapshot)."""
    world = single_world(**overrides)
    world.build(BTC)
    assert state_of(world) is BookState.SYNCED
    return world


def synced_pair() -> SyncWorld:
    """BTCUSDT is SYNCED and ETHUSDT is still being built."""
    world = make_sync_world()
    world.build(BTC)
    return world


# --- when the first snapshot is requested ---------------------------------------------------------


def test_nothing_is_requested_before_the_link_is_live_even_with_an_event_buffered() -> None:
    world = make_sync_world()
    world.feed(BTC, 90, 105, 80)  # the event arrives before the subscription is listed
    assert world.poll() == ()
    assert state_of(world) is BookState.BUFFERING
    world.sync.link_live(PUBLIC, 1)
    requests = world.poll()
    assert [item.symbol for item in requests] == [BTC]
    assert requests[0].limit == 1000
    assert requests[0].attempt == 1
    assert requests[0].link == PUBLIC


def test_no_snapshot_is_requested_for_a_live_link_with_no_event_before_the_quiet_time() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    assert world.poll() == ()
    world.advance(QUIET_SEED_NS / S - 0.001)
    assert world.poll() == ()
    world.advance(0.001)
    assert {item.symbol for item in world.poll()} == {BTC, ETH}


def test_a_request_is_issued_once_until_it_is_answered() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    first = world.poll()
    assert len(first) == 1
    world.advance(1)
    assert world.poll() == ()
    assert world.sync.is_wanted(first[0])


def test_the_events_that_arrive_before_the_response_stay_buffered_and_join() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.feed(
        BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(7))]
    )  # arrives during the REST call
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert state_of(world) is BookState.SYNCED
    view = world.world.view.book(BTC, None)
    assert view is not None
    assert view.bids[0] == (Decimal(100), Decimal(7))  # the second event was applied
    assert view.last_update_id == 110


def test_a_quiet_book_becomes_seeded_and_joins_with_its_first_event() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request, _) = sorted(world.poll(), key=lambda item: item.symbol)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert state_of(world) is BookState.SEEDED
    assert world.world.view.book(BTC, None) is not None  # a seeded book is usable
    world.feed(BTC, 101, 103, 100)  # pu == L: the direct successor of the snapshot
    assert state_of(world) is BookState.SYNCED


def test_a_seeded_book_ignores_old_events_and_joins_on_a_covering_one() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request, _) = sorted(world.poll(), key=lambda item: item.symbol)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    world.feed(BTC, 80, 99, 70)
    assert state_of(world) is BookState.SEEDED
    world.feed(BTC, 95, 105, 94)
    assert state_of(world) is BookState.SYNCED


# --- a snapshot that does not fit -----------------------------------------------------------------


def test_a_snapshot_older_than_the_buffer_is_fetched_again_at_once() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 200, 210, 190)
    (first,) = world.poll()
    world.sync.snapshot_arrived(first, ok(snapshot(100)))  # older than the first buffered event
    assert state_of(world) is BookState.STALE_SNAPSHOT
    assert evaluate_book(facts_of(world), world.settings.book_policy(), world.now).state is (
        DataState.UNKNOWN
    )
    (second,) = world.poll()
    assert second.attempt == 2
    world.sync.snapshot_arrived(second, ok(snapshot(205)))
    assert state_of(world) is BookState.SYNCED


def test_the_alignment_gives_up_after_the_attempts_and_the_book_is_rebuilt() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 200, 210, 190)
    for attempt in range(1, MAX_SNAPSHOT_ATTEMPTS + 1):
        (request,) = world.poll()
        assert request.attempt == attempt
        world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert world.sync.counters.snapshots_stale == MAX_SNAPSHOT_ATTEMPTS
    assert state_of(world) is BookState.DESYNC  # a failed build leaves a withdrawn book
    assert world.sync.counters.desyncs == {"ALIGN_FAILED": 1}
    assert world.sync.counters.resyncs_scheduled == 1
    assert world.poll() == ()  # the rebuild starts empty and waits for an event
    world.feed(BTC, 300, 310, 290)
    assert [item.attempt for item in world.poll()] == [1]


def test_the_alignment_deadline_counts_from_the_first_request() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 200, 210, 190)
    (first,) = world.poll()
    world.sync.snapshot_arrived(first, ok(snapshot(100)))  # stale: loads == 1
    world.advance(30)
    assert world.sync.counters.desyncs == {}  # exactly at the deadline it still fetches
    world.advance(0.001)
    assert world.poll() == ()  # the build is failed by the deadline, not asked again
    assert world.sync.counters.desyncs == {"ALIGN_FAILED": 1}


def test_a_gap_inside_the_buffer_fails_the_build_with_a_gap() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    world.feed(BTC, 120, 130, 110)  # pu 110 is not 105: a hole in the chain
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"GAP": 1}


def test_a_snapshot_the_book_refuses_fails_the_build_as_invalid() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    thin = snapshot(100, bids=BIDS[:2], asks=ASKS[:2])  # fewer than book.min_levels
    world.sync.snapshot_arrived(request, ok(thin))
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"INVALID": 1}


def test_the_snapshot_limit_that_was_asked_for_is_filled_in_when_the_client_left_it_out() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(snapshot(100, limit=None)))
    view = world.world.view.book(BTC, None)
    assert view is not None
    # 5 levels < the 1000 asked for: both sides are known entirely
    assert view.complete_bid
    assert view.complete_ask


# --- a REST failure is not the book's fault -------------------------------------------------------


def test_a_failed_request_backs_off_and_is_not_an_anomaly_of_the_book() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    waits = []
    request, _ = world.next_request()
    for _ in range(4):
        world.sync.snapshot_arrived(request, failed(MarketRestFault.TIMEOUT))
        request, waited = world.next_request()
        waits.append(waited)
    assert waits == [1.0, 2.0, 4.0, 8.0]
    assert world.sync.counters.desyncs == {}
    assert world.sync.counters.resyncs_scheduled == 0
    assert world.sync.counters.snapshot_faults == {"TIMEOUT": 4}


def test_the_backoff_stops_doubling_at_the_longest_wait() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    waits = []
    request, _ = world.next_request()
    for _ in range(9):
        world.sync.snapshot_arrived(request, failed())
        request, waited = world.next_request()
        waits.append(waited)
    assert waits == [1, 2, 4, 8, 16, 32, 60, 60, 60]
    assert FETCH_BACKOFF_MAX_NS == 60 * S


@pytest.mark.parametrize(
    "fault", [MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED]
)
def test_a_refusal_waits_at_least_as_long_as_the_rest_side_asked(fault: MarketRestFault) -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, failed(fault, retry_after_ns=90 * S))
    world.advance(89)
    assert world.poll() == ()
    world.advance(1)
    assert len(world.poll()) == 1


def test_a_refusal_without_a_wait_uses_the_default_wait() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, failed(MarketRestFault.THROTTLED))
    world.advance(29)
    assert world.poll() == ()
    world.advance(1)
    assert len(world.poll()) == 1


def test_a_request_that_is_never_answered_is_given_up_and_its_late_answer_is_discarded() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.advance(ABANDON_FACTOR * world.settings.book_align_deadline_s)
    assert world.poll() == ()  # still within the limit
    assert world.sync.is_wanted(request)
    world.advance(0.001)
    assert world.poll() == ()  # given up, now waiting out its backoff
    assert world.sync.counters.snapshots_abandoned == 1
    assert not world.sync.is_wanted(request)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert world.sync.counters.snapshots_discarded == 1
    assert state_of(world) is BookState.BUFFERING


def test_the_alignment_tries_five_snapshots_and_not_fewer() -> None:
    """Review B-09 (T12-43): four stale snapshots do not fail the build, the fifth does."""
    assert MAX_SNAPSHOT_ATTEMPTS == 5
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 200, 210, 190)
    for attempt in range(1, 5):
        (request,) = world.poll()
        assert request.attempt == attempt
        world.sync.snapshot_arrived(request, ok(snapshot(100)))
        assert state_of(world) is BookState.STALE_SNAPSHOT
        assert world.sync.counters.desyncs == {}
    (fifth,) = world.poll()
    assert fifth.attempt == 5
    world.sync.snapshot_arrived(fifth, ok(snapshot(100)))
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"ALIGN_FAILED": 1}


def test_twenty_events_in_a_row_ignored_make_a_synced_book_stuck_and_nineteen_do_not() -> None:
    """Review B-09 (T12-47): the plan number typed in; the other test uses the constant."""
    assert MAX_CONSECUTIVE_IGNORED == 20
    world = synced()
    for _ in range(19):
        world.feed(BTC, 50, 60, 40)
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.desyncs == {}
    world.feed(BTC, 50, 60, 40)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"STUCK": 1}


def test_an_unanswered_request_is_given_up_after_two_alignment_deadlines_and_not_before() -> None:
    """Review B-09 (T12-50): twice 30 s are 60 s, not twenty deadlines."""
    assert ABANDON_FACTOR == 2
    world = single_world()
    assert world.settings.book_align_deadline_s == 30
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.advance(60)
    assert world.poll() == ()
    assert world.sync.is_wanted(request)  # exactly 60 s: still waiting
    assert world.sync.counters.snapshots_abandoned == 0
    world.advance(0.001)
    world.poll()
    assert world.sync.counters.snapshots_abandoned == 1
    assert not world.sync.is_wanted(request)


def test_a_build_with_no_snapshot_after_the_deadline_starts_its_deadline_again() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, failed())
    world.advance(31)
    world.poll()
    assert world.sync.counters.fetch_deadline_restarts == 1
    assert world.sync.counters.desyncs == {}  # a REST outage is not an anomaly of the book


def test_the_buffer_overflow_restarts_the_build_and_is_counted_as_an_overflow_resync() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    last = 100
    for _ in range(MAX_BUFFER_EVENTS):
        world.feed(BTC, last + 1, last + 1, last)
        last += 1
    assert state_of(world) is BookState.BUFFERING
    world.feed(BTC, last + 1, last + 1, last)  # one more than the buffer holds
    assert world.sync.counters.build_overflows == 1
    assert world.world.store.counters.overflow_resyncs == 1
    assert state_of(world) is BookState.EMPTY  # a fresh build
    assert world.sync.counters.desyncs == {}  # not charged to the allowance


# --- keeping the book -----------------------------------------------------------------------------


def test_a_broken_chain_withdraws_the_book_and_it_is_rebuilt_at_once() -> None:
    world = synced()
    world.feed(BTC, 106, 110, 105)
    assert store_state(world) is BookState.SYNCED
    world.feed(BTC, 130, 140, 120)  # pu 120 is not 110
    assert state_of(world) is BookState.DESYNC
    assert store_state(world) is BookState.DESYNC
    assert world.world.view.book(BTC, None) is None  # nothing is offered from a withdrawn book
    verdict = evaluate_book(facts_of(world), world.settings.book_policy(), world.now)
    assert verdict.state is DataState.DESYNC
    assert world.sync.counters.desyncs == {"GAP": 1}
    assert world.world.store.resyncs() == {BTC: 1}
    world.feed(BTC, 150, 160, 140)  # the very next event is already buffered by the new build
    (request,) = world.poll()
    assert request.attempt == 1
    world.sync.snapshot_arrived(request, ok(snapshot(155)))
    assert state_of(world) is BookState.SYNCED
    assert store_state(world) is BookState.SYNCED


def test_events_of_a_withdrawn_book_are_dropped_until_the_rebuild_starts() -> None:
    world = synced(book_max_resyncs_per_hour=6)
    world.feed(BTC, 130, 140, 120)  # the first break: rebuilt at once
    world.feed(BTC, 141, 150, 140)
    assert world.sync.counters.depth_dropped_while_withdrawn == 0  # the new build took it
    world.sync.snapshot_arrived(world.next_request()[0], ok(snapshot(145)))
    world.feed(BTC, 170, 180, 160)  # the second break waits one second for its rebuild
    world.feed(BTC, 181, 190, 180)
    assert world.sync.counters.depth_dropped_while_withdrawn == 1
    assert state_of(world) is BookState.DESYNC


def test_a_crossed_book_is_withdrawn_as_crossed() -> None:
    world = synced()
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(102), Decimal(1))])  # bid above the best ask
    assert world.sync.counters.desyncs == {"CROSSED": 1}
    assert state_of(world) is BookState.DESYNC


def test_a_side_that_runs_thin_is_withdrawn_as_thin() -> None:
    world = synced()
    removals = [(price, Decimal(0)) for price, _ in BIDS[:3]]  # 5 levels to 2: below the minimum 3
    world.feed(BTC, 106, 110, 105, bids=removals)
    assert world.sync.counters.desyncs == {"THIN": 1}


def test_a_duplicate_event_changes_nothing() -> None:
    world = synced()
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(9))])
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(1))])
    view = world.world.view.book(BTC, None)
    assert view is not None
    assert view.bids[0] == (Decimal(100), Decimal(9))
    assert world.sync.counters.events_ignored_old == 1
    assert state_of(world) is BookState.SYNCED


def test_events_ignored_in_a_row_make_a_synced_book_stuck() -> None:
    world = synced()
    for _ in range(MAX_CONSECUTIVE_IGNORED - 1):
        world.feed(BTC, 50, 60, 40)
    assert state_of(world) is BookState.SYNCED
    world.feed(BTC, 50, 60, 40)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"STUCK": 1}


def test_an_applied_event_resets_the_ignored_streak() -> None:
    world = synced()
    for _ in range(MAX_CONSECUTIVE_IGNORED - 1):
        world.feed(BTC, 50, 60, 40)
    world.feed(BTC, 106, 110, 105)
    for _ in range(MAX_CONSECUTIVE_IGNORED - 1):
        world.feed(BTC, 50, 60, 40)
    assert state_of(world) is BookState.SYNCED


def test_a_seeded_book_that_only_ignores_events_is_stuck_after_the_alignment_deadline() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request, _) = sorted(world.poll(), key=lambda item: item.symbol)
    world.sync.snapshot_arrived(request, ok(snapshot(10_000)))  # far ahead of the stream
    assert state_of(world) is BookState.SEEDED
    world.feed(BTC, 50, 60, 40)
    world.advance(30)
    world.poll()
    assert state_of(world) is BookState.SEEDED  # exactly at the deadline
    world.advance(0.001)
    world.poll()
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"STUCK": 1}


def test_a_quiet_seeded_book_is_not_stuck() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.advance(5)
    (request, _) = sorted(world.poll(), key=lambda item: item.symbol)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    world.advance(600)
    world.poll()
    assert state_of(world) is BookState.SEEDED
    assert world.sync.counters.desyncs == {}


def test_an_event_of_another_host_family_is_dropped() -> None:
    world = synced()
    world.feed(BTC, 106, 110, 105, venue_tag=2)  # st=2 is a COIN-M row
    assert world.sync.counters.depth_venue_mismatches == 1
    view = world.world.view.book(BTC, None)
    assert view is not None
    assert view.last_update_id == 105  # the foreign event was not applied


def test_an_event_of_a_symbol_without_a_book_is_counted_not_stored() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed("SOLUSDT", 1, 2, 0)
    assert world.sync.counters.depth_unwatched == 1


# --- the top cross-check --------------------------------------------------------------------------


def test_a_matching_ticker_verifies_the_book() -> None:
    world = synced()
    world.tick(BTC, 100)  # the ticker before the event (the same top)
    world.feed(BTC, 106, 110, 105)
    world.advance(1)
    verified_before = facts_of(world).last_verified_mono_ns
    world.tick(BTC, 111)
    assert facts_of(world).last_verified_mono_ns == world.now
    assert verified_before != world.now
    assert world.sync.counters.book_tops_checked == 1


def test_two_mismatches_in_a_row_withdraw_the_book() -> None:
    world = synced()
    world.tick(BTC, 100)
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(9))])  # the stream says qty 1
    world.tick(BTC, 111)
    assert state_of(world) is BookState.SYNCED  # one mismatch is not enough
    assert facts_of(world).top_mismatch_streak == 1
    world.feed(BTC, 112, 115, 110, bids=[(Decimal(100), Decimal(9))])
    world.tick(BTC, 116)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"TOP_MISMATCH": 1}


def test_a_match_between_two_mismatches_keeps_the_book() -> None:
    world = synced()
    world.tick(BTC, 100)
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(9))])
    world.tick(BTC, 111)  # mismatch
    world.feed(BTC, 112, 115, 110, bids=[(Decimal(100), Decimal(1))])
    world.tick(BTC, 116)  # the top is the stream's again: a match
    world.feed(BTC, 117, 120, 115, bids=[(Decimal(100), Decimal(9))])
    world.tick(BTC, 121)
    assert state_of(world) is BookState.SYNCED


def test_the_throttled_all_symbol_stream_proves_nothing_about_order() -> None:
    world = synced()
    world.tick(BTC, 100, stream="!bookTicker")
    world.feed(BTC, 106, 110, 105, bids=[(Decimal(100), Decimal(9))])
    world.tick(BTC, 111, stream="!bookTicker")
    assert world.sync.counters.book_tops_checked == 0


def test_a_ticker_of_a_symbol_without_a_book_is_ignored() -> None:
    world = synced()
    world.tick("SOLUSDT", 100)
    assert world.sync.counters.book_tops_checked == 0


# --- the allowance --------------------------------------------------------------------------------


def break_book(world: SyncWorld, base: int) -> None:
    """A hole in the chain of a synced book: ``pu`` is not the last ``u``."""
    world.feed(BTC, base + 20, base + 30, base + 10)


def rebuild(world: SyncWorld, base: int) -> None:
    """Wait until the rebuild has started, feed one event and answer the snapshot: SYNCED again."""
    for _ in range(4000):
        world.poll()
        if next(row for row in world.sync.health(world.now) if row.symbol == BTC).building:
            break
        world.advance(0.25)
    else:
        raise AssertionError("the rebuild never started")
    world.feed(BTC, base + 1, base + 11, base - 10)
    request, _ = world.next_request()
    world.sync.snapshot_arrived(request, ok(snapshot(base + 5)))
    assert state_of(world) is BookState.SYNCED


def test_the_seventh_break_in_an_hour_leaves_the_book_out() -> None:
    world = synced()
    first_break = world.now
    base = 1_000
    for _ in range(world.settings.book_max_resyncs_per_hour):  # six are allowed
        break_book(world, base)
        assert state_of(world) is BookState.DESYNC
        rebuild(world, base + 100)
        base += 200
    assert world.sync.resync_policy.in_window(BTC, world.now) == 6
    break_book(world, base)
    assert state_of(world) is BookState.RESYNC_LIMITED
    assert store_state(world) is BookState.RESYNC_LIMITED
    verdict = evaluate_book(facts_of(world), world.settings.book_policy(), world.now)
    assert verdict.state is DataState.DESYNC
    assert world.sync.counters.resyncs_limited == 1
    assert world.sync.counters.resyncs_scheduled == 6
    until = world.sync.resync_policy.limited_until(BTC, world.now)
    assert until == first_break + 3600 * S  # when the oldest of the six leaves the hour
    health = [row for row in world.sync.health(world.now) if row.symbol == BTC]
    assert health[0].limited_until_mono_ns == until
    for _ in range(50):  # nothing starts during the cool-off, however long events keep coming
        world.advance(10)
        world.feed(BTC, base + 40, base + 50, base + 30)
        assert world.poll() == ()
        assert state_of(world) is BookState.RESYNC_LIMITED


def test_a_limited_book_is_rebuilt_when_the_window_has_room_again() -> None:
    world = synced(book_max_resyncs_per_hour=1)
    break_book(world, 1_000)
    rebuild(world, 1_100)
    world.advance(100)
    break_book(world, 1_300)  # a second break within the hour: limited
    assert state_of(world) is BookState.RESYNC_LIMITED
    until = world.sync.resync_policy.limited_until(BTC, world.now)
    assert until is not None
    world.advance((until - world.now) / S - 1)
    world.poll()
    assert state_of(world) is BookState.RESYNC_LIMITED
    world.advance(1)
    world.poll()
    world.feed(BTC, 1_400, 1_410, 1_390)
    assert [item.symbol for item in world.poll()] == [BTC]
    # the rebuild after the cool-off was asked for and counted like any other
    assert world.sync.counters.resyncs_scheduled == 2
    assert world.sync.resync_policy.in_window(BTC, world.now) == 1


def test_a_second_break_waits_the_backoff_before_the_rebuild_starts() -> None:
    world = synced()
    break_book(world, 1_000)
    rebuild(world, 1_100)
    break_book(world, 1_300)
    world.feed(BTC, 1_340, 1_350, 1_330)  # dropped: the book is withdrawn and not yet rebuilt
    assert world.sync.counters.depth_dropped_while_withdrawn == 1
    world.advance(0.9)
    world.poll()
    world.feed(BTC, 1_360, 1_370, 1_350)
    assert world.sync.counters.depth_dropped_while_withdrawn == 2
    world.advance(0.1)
    world.poll()
    assert (
        state_of(world) is BookState.DESYNC
    )  # the withdrawn book stays until the new one is ready
    world.feed(BTC, 1_400, 1_410, 1_390)
    assert [item.symbol for item in world.poll()] == [BTC]


# --- links, generations, targets ------------------------------------------------------------------


def test_a_lost_link_drops_its_books_and_the_next_connection_rebuilds_them_uncharged() -> None:
    world = synced()
    world.sync.link_lost(PUBLIC, 1, _failure())
    assert world.sync.counters.links_lost == 1
    assert state_of(world) is BookState.EMPTY
    assert world.poll() == ()
    world.sync.link_live(PUBLIC, 2)
    world.feed(BTC, 500, 510, 490, generation=2)
    (request,) = world.poll()
    assert request.generation == 2
    world.sync.snapshot_arrived(request, ok(snapshot(505)))
    assert state_of(world) is BookState.SYNCED
    assert world.sync.resync_policy.in_window(BTC, world.now) == 0
    assert world.sync.counters.desyncs == {}


def test_events_of_the_old_connection_are_dropped_after_the_new_one_is_active() -> None:
    world = synced()
    world.sync.link_lost(PUBLIC, 1, _failure())
    world.sync.link_live(PUBLIC, 2)
    world.feed(BTC, 500, 510, 490, generation=2)
    world.feed(BTC, 106, 110, 105, generation=1)
    assert world.sync.counters.depth_stale_generation == 1


def test_a_stopped_link_drops_its_books() -> None:
    world = synced()
    world.sync.link_stopped(PUBLIC)
    assert state_of(world) is BookState.EMPTY


def test_a_book_that_is_lost_while_a_snapshot_is_on_its_way_discards_the_answer() -> None:
    world = make_sync_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.link_lost(PUBLIC, 1, _failure())
    assert not world.sync.is_wanted(request)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert world.sync.counters.snapshots_discarded == 1


def test_a_link_without_books_is_ignored() -> None:
    world = synced()
    world.sync.link_live("fstream/market", 1)
    world.sync.link_lost("fstream/market", 1, _failure())
    assert state_of(world) is BookState.SYNCED


def test_targets_can_be_replaced_and_a_removed_symbol_loses_its_book() -> None:
    world = synced_pair()
    applied = world.sync.set_targets(
        [BookTarget(symbol=ETH, venue=ContractVenue.USD_M, link=PUBLIC)]
    )
    assert applied.removed == (BTC,)
    assert applied.added == ()
    assert world.sync.has_target(BTC) is False
    assert world.sync.facts(BTC, world.now) is None
    assert store_state(world) is BookState.EMPTY
    assert world.world.view.book(BTC, None) is None
    added = world.sync.set_targets(
        [
            BookTarget(symbol=ETH, venue=ContractVenue.USD_M, link=PUBLIC),
            BookTarget(symbol=BTC, venue=ContractVenue.USD_M, link=PUBLIC),
        ]
    )
    assert added.added == (BTC,)
    world.feed(BTC, 90, 105, 80)
    assert state_of(world) is BookState.BUFFERING


def test_a_symbol_added_to_a_live_link_gets_its_book_at_once() -> None:
    world = make_sync_world(targets=[(BTC, ContractVenue.USD_M, PUBLIC)])
    world.sync.link_live(PUBLIC, 1)
    world.sync.set_targets(
        [
            BookTarget(symbol=BTC, venue=ContractVenue.USD_M, link=PUBLIC),
            BookTarget(symbol=ETH, venue=ContractVenue.USD_M, link=PUBLIC),
        ]
    )
    assert state_of(world, ETH) is BookState.EMPTY
    world.advance(5)
    assert {item.symbol for item in world.poll()} == {BTC, ETH}


def test_more_targets_than_book_max_symbols_are_refused() -> None:
    world = single_world(book_max_symbols=1)
    with pytest.raises(ValueError, match=r"book\.max_symbols"):
        world.sync.set_targets(
            [
                BookTarget(symbol=BTC, venue=ContractVenue.USD_M, link=PUBLIC),
                BookTarget(symbol=ETH, venue=ContractVenue.USD_M, link=PUBLIC),
            ]
        )


def test_a_symbol_twice_is_refused() -> None:
    world = make_sync_world()
    item = BookTarget(symbol=BTC, venue=ContractVenue.USD_M, link=PUBLIC)
    with pytest.raises(ValueError, match="once"):
        world.sync.set_targets([item, item])


@pytest.mark.parametrize("bad", ["", " ", "A B", "x" * 65])
def test_a_target_names_a_usable_symbol(bad: str) -> None:
    with pytest.raises(ValueError, match="symbol"):
        BookTarget(symbol=bad, venue=ContractVenue.USD_M, link=PUBLIC)


def test_a_target_names_a_link_and_a_venue() -> None:
    with pytest.raises(ValueError, match="link"):
        BookTarget(symbol=BTC, venue=ContractVenue.USD_M, link="")
    with pytest.raises(TypeError, match="venue"):
        BookTarget(symbol=BTC, venue="USD_M", link=PUBLIC)  # type: ignore[arg-type]


def test_a_coin_m_book_is_read_from_its_own_venue_over_its_own_link() -> None:
    world = make_sync_world(targets=[(COIN, ContractVenue.COIN_M, COIN_PUBLIC)])
    world.sync.link_live(COIN_PUBLIC, 1)
    world.feed(COIN, 90, 105, 80, link=COIN_PUBLIC, venue_tag=2)
    (request,) = world.poll()
    assert (request.venue, request.link) == (ContractVenue.COIN_M, COIN_PUBLIC)
    world.sync.snapshot_arrived(request, ok(snapshot(100)))
    assert state_of(world, COIN) is BookState.SYNCED


# --- asked from outside ---------------------------------------------------------------------------


def test_a_resync_can_be_demanded_and_a_verification_noted() -> None:
    world = synced()
    world.advance(10)
    assert world.sync.note_verified(BTC, world.now) is True
    assert facts_of(world).last_verified_mono_ns == world.now
    assert world.sync.demand_resync(BTC, SyncReason.REST_AHEAD) is True
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"REST_AHEAD": 1}
    assert world.sync.demand_resync(BTC, SyncReason.REST_AHEAD) is False  # already withdrawn
    assert world.sync.note_verified(BTC, world.now) is False  # a withdrawn book is not verified
    assert world.sync.demand_resync("SOLUSDT", SyncReason.REQUESTED) is False


@pytest.mark.parametrize("kind", ["depth", "book_top"])
def test_a_sink_failure_withdraws_the_book_of_that_symbol_and_no_other(kind: str) -> None:
    """Concurrency review F6: a bug in the sink path rebuilds the book and keeps the link."""
    world = synced_pair()
    world.advance(10)
    other_before = state_of(world, ETH)
    world.sync.on_sink_failure(kind, BTC)
    assert state_of(world) is BookState.DESYNC
    assert world.sync.counters.desyncs == {"INVALID": 1}
    assert state_of(world, ETH) is other_before  # the other book is left alone


def test_a_sink_failure_for_a_symbol_without_a_book_is_harmless() -> None:
    world = synced()
    world.sync.on_sink_failure("depth", "SOLUSDT")  # not watched here: nothing happens
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.desyncs == {}


def test_restart_books_builds_everything_again_without_charging_the_allowance() -> None:
    world = synced_pair()
    assert world.sync.restart_books() == 2
    assert state_of(world) is BookState.EMPTY
    assert world.sync.resync_policy.in_window(BTC, world.now) == 0
    assert world.sync.counters.books_restarted == 2
    world.feed(BTC, 500, 510, 490)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(snapshot(505)))
    assert state_of(world) is BookState.SYNCED


def test_the_facts_of_a_symbol_without_a_book_are_none_and_of_a_new_one_are_unknown() -> None:
    world = make_sync_world()
    assert world.sync.facts("SOLUSDT", world.now) is None
    facts = facts_of(world)
    assert facts.state is BookState.EMPTY
    assert facts.last_verified_mono_ns is None
    assert evaluate_book(facts, world.settings.book_policy(), world.now).state is DataState.UNKNOWN


def test_a_book_is_unverified_after_book_verify_max_age_s() -> None:
    world = synced()
    limit = world.settings.book_verify_max_age_s
    world.advance(limit)
    assert evaluate_book(facts_of(world), world.settings.book_policy(), world.now).state is (
        DataState.FRESH
    )
    world.advance(0.001)
    assert evaluate_book(facts_of(world), world.settings.book_policy(), world.now).state is (
        DataState.UNKNOWN
    )


def test_the_health_rows_describe_every_book() -> None:
    world = synced_pair()
    rows = {row.symbol: row for row in world.sync.health(world.now)}
    assert set(rows) == {BTC, ETH}
    assert rows[BTC].state is BookState.SYNCED
    assert rows[BTC].last_update_id == 105
    assert rows[BTC].verified_age_ms == 0
    assert rows[ETH].state is BookState.EMPTY
    assert rows[ETH].building is True
    assert world.sync.book_states() == {BTC: BookState.SYNCED, ETH: BookState.EMPTY}


def _failure() -> LinkFailure:
    return LinkFailure(LinkFailureKind.NETWORK, "test")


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
    last = 105
    for _ in range(4):
        world.feed(BTC, last + 1, last + 5, last, asks=deep)
        last += 5
        world.tick(BTC, last + 1)
    assert world.sync.counters.book_tops_checked == 4
    assert facts_of(world).top_mismatch_streak == 0
    assert state_of(world) is BookState.SYNCED
    view = world.world.view.book(BTC, None)
    assert view is not None
    assert view.asks[4] == deep[0]  # the book carries the wrong quantity and nobody noticed


def test_a_ticker_that_moves_the_top_after_the_depth_event_is_no_false_mismatch() -> None:
    world = synced()
    world.tick(BTC, 100)
    world.feed(
        BTC, 106, 110, 105, bids=[(BIDS[3][0], Decimal(7))]
    )  # a deeper bid; the top is as it was
    world.tick(BTC, 112, bid=(BIDS[0][0], Decimal(8)))  # the top moved at id 112, after the event
    assert facts_of(world).top_mismatch_streak == 0
    assert world.sync.counters.book_tops_checked == 1
    assert state_of(world) is BookState.SYNCED


def test_the_late_answer_of_an_abandoned_request_is_not_loaded_into_the_next_request() -> None:
    """Mutant M23 of the concurrency review: a snapshot is loaded into whatever build is current."""
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (first,) = world.poll()
    world.advance(ABANDON_FACTOR * world.settings.book_align_deadline_s + 0.001)
    assert world.poll() == ()  # the first request is given up
    second = None
    for _ in range(300):  # after its backoff the book asks again
        world.advance(1)
        asked = world.poll()
        if asked:
            (second,) = asked
            break
    assert second is not None
    assert second.ticket != first.ticket
    world.sync.snapshot_arrived(first, ok(snapshot(100)))  # the answer of the old request
    assert world.sync.counters.snapshots_discarded == 1
    assert world.sync.counters.snapshots_loaded == 0
    assert state_of(world) is not BookState.SYNCED
    world.sync.snapshot_arrived(second, ok(snapshot(100)))  # the answer that was waited for
    assert state_of(world) is BookState.SYNCED
    assert world.sync.counters.snapshots_loaded == 1
