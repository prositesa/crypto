"""Books across connections (task T12): common cause, proactive refresh, rotation generations.

A connection is a generation of its link. A reconnect rebuilds every book from scratch; a rotation
builds the books of the replacement connection in parallel and the store switches to them when they
are all usable (make-before-break). When most books of one link break together the connection is at
fault, so the hourly allowance is not burnt and the link is asked to restart. A healthy book whose
known depth erodes is replaced by a fresh one before it can turn THIN.
"""

from decimal import Decimal
from itertools import pairwise

from tests.unit.marketdata.bookkit import (
    ASKS,
    BIDS,
    BTC,
    ETH,
    MANY,
    PUBLIC,
    SyncWorld,
    many_world,
    ok,
    single_world,
    snapshot,
)
from tests.unit.marketdata.support import S
from trader.marketdata.book_sync import (
    REFRESH_CHECK_NS,
    REFRESH_MIN_INTERVAL_NS,
    GenerationState,
    SnapshotRequest,
    SyncReason,
)
from trader.marketdata.link import LinkFailure, LinkFailureKind
from trader_domain.order_book import BookState


def state_of(world: SyncWorld, symbol: str = BTC) -> BookState:
    facts = world.sync.facts(symbol, world.now)
    assert facts is not None
    return facts.state


def store_book_id(world: SyncWorld, symbol: str = BTC) -> int | None:
    snapshot_ = world.world.store.snapshot(symbol)
    assert snapshot_ is not None
    return snapshot_.book_last_update_id


# --- the common cause -----------------------------------------------------------------------------


def break_chain(world: SyncWorld, symbol: str, base: int = 1_000) -> None:
    world.feed(symbol, base + 20, base + 30, base + 10)


def test_most_books_of_a_link_breaking_together_ask_for_the_link_to_end() -> None:
    world = many_world(6)
    names = MANY[:6]
    world.build_all(names)
    for symbol in names[:2]:
        break_chain(world, symbol)
    assert world.faults == []  # two of six are not half
    break_chain(world, names[2])
    assert world.faults == [(PUBLIC, 1, tuple(sorted(names[:3])))]
    assert world.sync.counters.common_cause_events == 1
    assert world.sync.counters.link_restarts_asked == 1


def test_the_connections_fault_is_not_charged_to_the_books() -> None:
    world = many_world(6)
    names = MANY[:6]
    world.build_all(names)
    for symbol in names[:3]:
        break_chain(world, symbol)
    for symbol in names[:3]:
        assert world.sync.resync_policy.in_window(symbol, world.now) == 0
    # each of them is rebuilt at once, not after a backoff
    for symbol in names[:3]:
        world.feed(symbol, 500, 510, 490)
    assert {item.symbol for item in world.poll()} == set(names[:3])


def test_the_link_is_asked_once_per_connection_however_many_books_break() -> None:
    world = many_world(6)
    names = MANY[:6]
    world.build_all(names)
    for symbol in names:
        break_chain(world, symbol)
    assert len(world.faults) == 1


def test_breaks_far_apart_in_time_are_each_charged_and_nobody_is_asked() -> None:
    world = many_world(6)
    names = MANY[:6]
    world.build_all(names)
    for index, symbol in enumerate(names[:3]):
        break_chain(world, symbol, base=1_000 + index * 100)
        world.advance(6)
    assert world.faults == []
    assert all(world.sync.resync_policy.in_window(symbol, world.now) == 1 for symbol in names[:3])


def test_a_synchroniser_without_a_fault_sink_keeps_working() -> None:
    world = many_world(6)
    world.sync.set_fault_sink(None)
    names = MANY[:6]
    world.build_all(names)
    for symbol in names[:4]:
        break_chain(world, symbol)
    assert world.sync.counters.common_cause_events == 1
    assert world.sync.counters.link_restarts_asked == 0
    assert world.sync.counters.fault_sink_errors == 0


def test_a_fault_sink_that_raises_is_counted_and_never_reaches_the_event_path() -> None:
    world = many_world(6)

    def broken(link: str, generation: int, symbols: tuple[str, ...]) -> None:
        del link, generation, symbols
        raise RuntimeError("bug in the sink")

    world.sync.set_fault_sink(broken)
    names = MANY[:6]
    world.build_all(names)
    for symbol in names[:3]:
        break_chain(world, symbol)
    assert world.sync.counters.fault_sink_errors == 1


# --- the proactive refresh ------------------------------------------------------------------------


def censored(last_update_id: int, extra_bid: str | None = None) -> object:
    """A snapshot of five levels per side cut off at its limit of five: both sides are censored."""
    bids = list(BIDS)
    if extra_bid is not None:
        bids[0] = (Decimal(extra_bid), Decimal(3))
    return snapshot(last_update_id, bids=bids, limit=5)


def censored_world() -> SyncWorld:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(censored(100)))  # type: ignore[arg-type]
    assert state_of(world) is BookState.SYNCED
    return world


def start_refresh(world: SyncWorld) -> SnapshotRequest:
    """Let the first look at erosion happen, buffer one event in the new build, get its request."""
    world.advance((REFRESH_CHECK_NS - 1) / S)
    assert world.poll() == ()  # the first look is a check interval after the build
    assert not world.sync.health(world.now)[0].building
    world.advance(1 / S)
    assert world.poll() == ()  # the look starts the refresh build; it holds no event yet
    world.feed(BTC, 106, 110, 105)
    (request,) = world.poll()
    return request


def test_a_book_whose_known_range_is_eroding_is_refreshed_before_it_runs_thin() -> None:
    world = censored_world()  # 5 levels per side < 2 x book.min_levels (3), both sides cut off
    request = start_refresh(world)
    assert (request.symbol, request.attempt) == (BTC, 1)
    health = world.sync.health(world.now)[0]
    assert health.state is BookState.SYNCED  # the old book serves meanwhile
    old = world.world.view.book(BTC, None)
    assert old is not None
    assert old.last_update_id == 110
    world.feed(BTC, 111, 115, 110)
    world.sync.snapshot_arrived(request, ok(censored(112, extra_bid="100.5")))  # type: ignore[arg-type]
    fresh = world.world.view.book(BTC, None)
    assert fresh is not None
    assert fresh.bids[0][0] == Decimal("100.5")
    assert fresh.last_update_id == 115
    assert world.sync.counters.proactive_refreshes == 1
    assert world.sync.counters.desyncs == {}  # not an anomaly
    assert world.sync.resync_policy.in_window(BTC, world.now) == 0


def test_a_book_is_refreshed_at_most_once_a_minute() -> None:
    world = censored_world()
    done: list[int] = []
    for second in range(1, 200):
        world.advance(1)
        world.feed(BTC, 105 + second * 10 + 1, 105 + second * 10 + 5, 105 + second * 10 - 5)
        for request in world.poll():
            world.sync.snapshot_arrived(request, ok(censored(105 + second * 10 + 3)))  # type: ignore[arg-type]
        if world.sync.counters.proactive_refreshes > len(done):
            done.append(world.now)
    assert 3 <= len(done) <= 4  # about one a minute over 200 s
    assert all(later - earlier >= REFRESH_MIN_INTERVAL_NS for earlier, later in pairwise(done))
    assert REFRESH_MIN_INTERVAL_NS == 60 * S


def test_a_side_that_is_known_entirely_is_never_refreshed() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(snapshot(100, limit=1000)))  # 5 < 1000: all of it
    for _ in range(100):
        world.advance(1)
        assert world.poll() == ()
    assert world.sync.counters.proactive_refreshes == 0


def test_a_deep_enough_censored_book_is_left_alone() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    bids = tuple((Decimal(100 - step), Decimal(1)) for step in range(8))
    asks = tuple((Decimal(101 + step), Decimal(1)) for step in range(8))
    world.sync.snapshot_arrived(request, ok(snapshot(100, bids=bids, asks=asks, limit=8)))
    for _ in range(100):
        world.advance(1)
        assert world.poll() == ()  # 8 levels >= 2 x 3


def test_a_refresh_that_fails_leaves_the_serving_book_and_costs_no_resync() -> None:
    world = censored_world()
    request = start_refresh(world)
    world.feed(BTC, 111, 115, 110)
    # a snapshot the new build cannot use (a thin one): the build fails, the serving book stays
    thin = snapshot(112, bids=BIDS[:2], asks=ASKS[:2], limit=5)
    world.sync.snapshot_arrived(request, ok(thin))
    assert world.sync.counters.refresh_failures == 1
    assert world.sync.counters.proactive_refreshes == 0
    assert world.sync.counters.desyncs == {}
    assert state_of(world) is BookState.SYNCED
    assert store_book_id(world) == 115
    assert world.sync.resync_policy.in_window(BTC, world.now) == 0
    world.advance(30)
    world.feed(BTC, 116, 120, 115)
    assert world.poll() == ()  # no second refresh within a minute of the failed one


# --- rotation: generations ------------------------------------------------------------------------


def test_a_replacement_builds_in_parallel_and_the_store_switches_on_commit() -> None:
    world = single_world()
    world.build(BTC)
    world.feed(BTC, 106, 110, 105)
    assert store_book_id(world) == 110
    world.feed(BTC, 300, 310, 290, generation=2)  # the replacement delivers while the old serves
    assert store_book_id(world) == 110
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.BUILDING
    assert world.sync.begin_generation(PUBLIC, 2) is GenerationState.BUILDING
    requests = [item for item in world.poll() if item.generation == 2]
    assert [item.symbol for item in requests] == [BTC]
    world.sync.snapshot_arrived(requests[0], ok(snapshot(305)))
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.READY
    assert store_book_id(world) == 110  # not yet switched
    assert world.sync.commit_generation(PUBLIC, 2) is True
    assert store_book_id(world) == 310
    assert world.sync.generation_state(PUBLIC, 1) is GenerationState.GONE
    world.feed(BTC, 106, 110, 105, generation=1)  # the old connection is still draining
    assert world.sync.counters.depth_stale_generation == 1
    world.feed(BTC, 311, 320, 310, generation=2)
    assert store_book_id(world) == 320
    assert world.sync.counters.generations_committed == 1


def test_the_old_books_keep_serving_while_the_new_generation_builds() -> None:
    world = single_world()
    world.build(BTC)
    world.feed(BTC, 300, 310, 290, generation=2)
    world.feed(BTC, 106, 110, 105)  # the old generation is still applied
    assert store_book_id(world) == 110
    assert world.world.view.book(BTC, None) is not None


def test_a_standby_generation_that_cannot_join_is_not_ready() -> None:
    world = single_world()
    world.build(BTC)
    world.sync.begin_generation(PUBLIC, 2)
    world.advance(10)
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.BUILDING


def test_a_discarded_standby_generation_leaves_the_active_one_untouched() -> None:
    world = single_world()
    world.build(BTC)
    world.feed(BTC, 300, 310, 290, generation=2)
    assert world.sync.discard_generation(PUBLIC, 2) is True
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.GONE
    assert world.sync.discard_generation(PUBLIC, 2) is False
    assert world.sync.discard_generation(PUBLIC, 1) is False  # the active one is never discarded
    world.feed(BTC, 106, 110, 105)
    assert store_book_id(world) == 110
    assert world.sync.counters.generations_discarded == 1


def test_a_link_without_books_is_ready_at_once() -> None:
    world = single_world()
    assert world.sync.begin_generation("fstream/market", 2) is GenerationState.READY
    assert world.sync.generation_state("fstream/market", 2) is GenerationState.READY
    assert world.sync.commit_generation("fstream/market", 2) is True


def test_a_generation_below_the_active_one_cannot_be_built() -> None:
    world = single_world()
    world.sync.link_lost(PUBLIC, 1, _failure())
    world.sync.link_live(PUBLIC, 3)
    assert world.sync.begin_generation(PUBLIC, 2) is GenerationState.GONE


def test_a_second_live_link_report_of_the_same_connection_changes_nothing() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)
    (request,) = world.poll()
    world.sync.link_live(PUBLIC, 1)
    assert world.poll() == ()
    assert world.sync.is_wanted(request)


def test_a_reconnect_that_was_never_reported_lost_still_starts_from_scratch() -> None:
    world = single_world()
    world.build(BTC)
    world.sync.link_live(PUBLIC, 2)  # no link_lost came first
    assert state_of(world) is BookState.EMPTY
    world.feed(BTC, 500, 510, 490, generation=2)
    (request,) = world.poll()
    assert request.generation == 2


def test_the_second_symbol_of_a_link_is_built_with_the_first() -> None:
    world = many_world(2)
    world.build_all((BTC, ETH))
    assert state_of(world, BTC) is BookState.SYNCED
    assert state_of(world, ETH) is BookState.SYNCED
    assert SyncReason.GAP.value == "GAP"
    assert ASKS[0][0] == Decimal(101)


def _failure() -> LinkFailure:
    return LinkFailure(LinkFailureKind.NETWORK, "test")


def fail_the_standby_build(world: SyncWorld) -> None:
    """Five snapshots that are older than the buffered events of generation 2: ALIGN_FAILED."""
    world.sync.begin_generation(PUBLIC, 2)
    world.feed(BTC, 300, 310, 290, generation=2)
    for attempt in range(1, 6):
        (request,) = [item for item in world.poll() if item.generation == 2]
        assert request.attempt == attempt
        world.sync.snapshot_arrived(request, ok(snapshot(100)))


def test_a_standby_generation_whose_build_failed_is_not_ready_although_its_book_exists() -> None:
    """Review B-10 (T12-69): a failed build leaves a withdrawn (DESYNC) book in place; a withdrawn
    book is not usable, so the supervisor must not hand over to the generation that holds it."""
    world = single_world()
    world.build(BTC)
    fail_the_standby_build(world)
    assert world.sync.counters.desyncs == {"ALIGN_FAILED": 1}
    assert world.sync.generation_state(PUBLIC, 2) is GenerationState.BUILDING
    assert world.sync.generation_state(PUBLIC, 1) is GenerationState.READY
    assert store_book_id(world) is not None  # and the active generation still serves
    assert state_of(world) is BookState.SYNCED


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
