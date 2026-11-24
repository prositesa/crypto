"""The books of the hub on the CAPTURED sequences (task T12): every family synchronises.

The seven captures of ``tests/unit/domain/data`` (public Binance Futures data of 2026-10-10, see its
README) are replayed through the synchroniser as the ingest path would deliver them: the link goes
live, the events arrive, the snapshot answers where it answered on the wire (after ``k`` events, or
before any), the rest of the events follow. They cover the join shapes of decision D2: the snapshot
inside an event, ``u == L``, a single-id event, ``pu == L`` with no covering event at all, USD-M, a
quarterly, a TradFi perpetual and a COIN-M perpetual over ``dstream`` with a ``dapi`` snapshot.
"""

from dataclasses import replace

import pytest

from tests.unit.domain.order_book_support import CASE_NAMES, Case, delta_from_wire, load_case
from tests.unit.marketdata.bookkit import (
    COIN_PUBLIC,
    PUBLIC,
    SyncWorld,
    ok,
    universe_world,
)
from tests.unit.marketdata.support import S
from trader.marketdata.book_sync import QUIET_SEED_NS
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import DepthEvent
from trader_domain.order_book import BookState


def venue_and_link(case: Case) -> tuple[ContractVenue, str]:
    if case.name == "btcusd_perp_coinm":
        return ContractVenue.COIN_M, COIN_PUBLIC
    return ContractVenue.USD_M, PUBLIC


def world_for(case: Case, **overrides: object) -> SyncWorld:
    venue, link = venue_and_link(case)
    return universe_world([(case.symbol, venue, link)], **overrides)


def deliver(world: SyncWorld, case: Case, index: int) -> None:
    venue, link = venue_and_link(case)
    event = DepthEvent(
        stream=case.stream,
        delta=delta_from_wire(case.raw_events[index]),
        venue_tag=2 if venue is ContractVenue.COIN_M else 1,
    )
    world.sync.on_depth(event, world.receipt(), world.source(link, 1))
    world.advance(0.1)


def replay(world: SyncWorld, case: Case) -> None:
    """Deliver the events and the snapshot in the order they arrived on the wire."""
    _, link = venue_and_link(case)
    world.sync.link_live(link, 1)
    before = case.snapshot_after
    if before == 0:
        world.advance(
            QUIET_SEED_NS / S
        )  # a quiet book: nothing arrives, the snapshot is read anyway
    for index in range(before):
        deliver(world, case, index)
    (request,) = world.poll()
    assert request.symbol == case.symbol
    world.sync.snapshot_arrived(request, ok(case.snapshot))
    for index in range(before, len(case.raw_events)):
        deliver(world, case, index)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_book_synchronises_on_every_captured_sequence(name: str) -> None:
    case = load_case(name)
    world = world_for(case)
    replay(world, case)
    facts = world.sync.facts(case.symbol, world.now)
    assert facts is not None
    assert facts.state is BookState.SYNCED
    assert world.sync.counters.desyncs == {}
    assert world.sync.resync_policy.in_window(case.symbol, world.now) == 0
    view = world.world.view.book(case.symbol, None)
    assert view is not None
    assert view.last_update_id == case.deltas[-1].last_id
    snapshot = world.world.store.snapshot(case.symbol)
    assert snapshot is not None
    assert snapshot.book_state is BookState.SYNCED
    assert snapshot.book_last_update_id == case.deltas[-1].last_id


def test_the_quiet_symbol_whose_snapshot_predates_every_event_joins_through_pu() -> None:
    case = load_case("lgelectronicsusdt_prev_id")
    world = world_for(case)
    venue, link = venue_and_link(case)
    world.sync.link_live(link, 1)
    world.advance(QUIET_SEED_NS / S)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(case.snapshot))
    facts = world.sync.facts(case.symbol, world.now)
    assert facts is not None
    assert facts.state is BookState.SEEDED
    first = case.deltas[0]
    assert first.first_id > case.snapshot_id
    assert first.prev_id == case.snapshot_id
    deliver(world, case, 0)
    facts = world.sync.facts(case.symbol, world.now)
    assert facts is not None
    assert facts.state is BookState.SYNCED
    assert venue is ContractVenue.USD_M


def test_the_book_equals_the_later_snapshot_of_the_minute_long_capture() -> None:
    case = load_case("xauusdt_chain")
    world = world_for(case)
    replay(world, case)
    assert case.next_snapshot is not None
    view = world.world.view.book(case.symbol, 100)
    assert view is not None
    assert view.last_update_id == case.next_snapshot.last_update_id
    assert view.bids == case.next_snapshot.bids
    assert view.asks == case.next_snapshot.asks


def test_a_snapshot_response_that_arrives_late_still_finds_its_event_in_the_buffer() -> None:
    """The joining event arrived BEFORE the response in 5 of 8 snapshots (plan decision D2)."""
    for name in ("nvdausdt_equal_end", "btcusd_perp_coinm", "btcusdt_261225_equal_end"):
        case = load_case(name)
        assert case.snapshot_after > 0
        world = world_for(case)
        replay(world, case)
        assert world.sync.counters.snapshots_stale == 0
        assert world.sync.counters.snapshots_requested == 1


def test_a_snapshot_taken_before_the_buffered_events_is_fetched_again_on_a_capture() -> None:
    case = load_case("btcusdt_straddle")
    world = world_for(case)
    _, link = venue_and_link(case)
    world.sync.link_live(link, 1)
    for index in range(case.snapshot_after):
        deliver(world, case, index)
    (first,) = world.poll()
    older = case.snapshot
    stale = replace(older, last_update_id=case.deltas[0].first_id - 1_000)
    world.sync.snapshot_arrived(first, ok(stale))
    (second,) = world.poll()
    assert second.attempt == 2
    world.sync.snapshot_arrived(second, ok(case.snapshot))
    facts = world.sync.facts(case.symbol, world.now)
    # the real snapshot is newer than the four buffered events: they are dropped, the book waits
    assert facts is not None
    assert facts.state is BookState.SEEDED
    for index in range(case.snapshot_after, len(case.raw_events)):
        deliver(world, case, index)
    facts = world.sync.facts(case.symbol, world.now)
    assert facts is not None
    assert facts.state is BookState.SYNCED
    assert world.sync.counters.snapshots_stale == 1


def test_dropping_one_event_of_a_capture_is_found_as_a_gap() -> None:
    case = load_case("btcusdt_straddle")
    world = world_for(case)
    _, link = venue_and_link(case)
    world.sync.link_live(link, 1)
    for index in range(case.snapshot_after):
        deliver(world, case, index)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(case.snapshot))
    skipped = case.snapshot_after + 2
    for index in range(case.snapshot_after, len(case.raw_events)):
        if index != skipped:
            deliver(world, case, index)
    assert world.sync.counters.desyncs == {"GAP": 1}
    facts = world.sync.facts(case.symbol, world.now)
    assert facts is not None
    assert facts.state is BookState.DESYNC  # withdrawn, rebuild under way
    assert world.sync.counters.builds_started == 2
