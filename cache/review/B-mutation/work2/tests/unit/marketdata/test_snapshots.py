"""The snapshot scheduler (task T12): paced, bounded, honest about refusals, leaves nothing behind.

The scheduler is the asyncio shell of the book synchroniser. These tests run it on a virtual clock
(``VirtualWaiter`` and ``Driver``) over a scripted REST port, mostly with the real synchroniser
behind it: 25 books built at once are paced at four starts a second with two calls in flight at the
most, a refusal of the shared budget holds every request until the budget says so (and nobody
loops),
a request nobody wants any more costs no call, and cancelling the loop leaves no task.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from itertools import pairwise
from typing import Any

import pytest

from tests.unit.marketdata.bookkit import (
    BTC,
    ETH,
    MANY,
    PUBLIC,
    FakeDepthRest,
    SyncWorld,
    many_world,
    refusal,
    single_world,
    snapshot,
)
from tests.unit.marketdata.hubkit import MS, Driver, S, VirtualWaiter
from tests.unit.marketdata.support import run_async
from trader.marketdata.book_sync import (
    BookSynchroniser,
    GenerationState,
    SnapshotOutcome,
    SnapshotRequest,
)
from trader.marketdata.snapshots import (
    MAX_IN_FLIGHT,
    POLL_NS,
    REFUSAL_DEFAULT_WAIT_NS,
    SPACING_NS,
    BookGenerationHook,
    SnapshotScheduler,
)
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestFault
from trader_domain.order_book import BookState


class Harness:
    """A scheduler over a scripted REST port and a synchroniser world, on virtual time."""

    def __init__(self, world: SyncWorld, round_trip_s: float = 0.3) -> None:
        self.world = world
        clock = world.world.clock
        assert isinstance(clock, ManualClock)
        self.waiter = VirtualWaiter(clock)
        self.driver = Driver(clock, self.waiter)
        self.rest = FakeDepthRest(clock, self.waiter, round_trip_ns=round(round_trip_s * S))
        self.scheduler = SnapshotScheduler(self.rest, clock, self.waiter)
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self.scheduler.run(self.world.sync))

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            async with asyncio.timeout(5):  # a loop that does not stop is a failure, not a hang
                await asyncio.gather(self.task, return_exceptions=True)
            self.task = None


def run_with(
    world: SyncWorld,
    scenario: Callable[[Harness], Awaitable[None]],
    *,
    round_trip_s: float = 0.3,
) -> Harness:
    harness = Harness(world, round_trip_s)

    async def main() -> None:
        harness.start()
        try:
            await scenario(harness)
        finally:
            await harness.stop()
        others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        assert others == []

    run_async(main())
    return harness


def serve_all(harness: Harness, symbols: Sequence[str], snapshot_id: int = 100) -> None:
    for symbol in symbols:
        harness.rest.serve(symbol, snapshot(snapshot_id))


# --- pacing ---------------------------------------------------------------------------------------


def test_twenty_five_books_are_built_at_four_starts_a_second_with_two_calls_in_flight() -> None:
    names = MANY[:25]
    world = many_world(25, book_max_symbols=25)
    world.sync.link_live(PUBLIC, 1)
    for name in names:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, names)
        await harness.driver.seconds(12)
        assert all(
            harness.world.sync.facts(name, harness.world.now).state is BookState.SYNCED  # type: ignore[union-attr]
            for name in names
        )

    harness = run_with(world, scenario)
    calls = harness.rest.calls
    assert len(calls) == 25
    assert harness.rest.high_water == MAX_IN_FLIGHT == 2
    starts = [call.started_ns for call in calls]
    assert all(later - earlier >= SPACING_NS for earlier, later in pairwise(starts))
    assert starts[-1] - starts[0] >= 24 * SPACING_NS  # 25 snapshots take at least six seconds
    assert starts[-1] - starts[0] <= 8 * S
    assert {call.limit for call in calls} == {1000}
    assert harness.scheduler.counters.completed == 25
    assert harness.scheduler.counters.high_water == 2
    assert harness.world.sync.counters.snapshots_loaded == 25


def test_a_request_is_made_for_the_venue_of_the_symbol() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, [BTC])
        await harness.driver.seconds(2)

    harness = run_with(world, scenario)
    assert [(call.venue, call.symbol) for call in harness.rest.calls] == [
        (ContractVenue.USD_M, BTC)
    ]


# --- refusals -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fault",
    [MarketRestFault.BUDGET_REFUSED, MarketRestFault.THROTTLED, MarketRestFault.BANNED],
)
def test_a_refusal_holds_every_request_until_the_wait_is_over_and_nobody_loops(
    fault: MarketRestFault,
) -> None:
    world = many_world(3)
    world.sync.link_live(PUBLIC, 1)
    for name in MANY[:3]:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        harness.rest.serve(MANY[0], refusal(fault, 20), snapshot(100))
        harness.rest.serve(MANY[1], snapshot(100))
        harness.rest.serve(MANY[2], snapshot(100))
        await harness.driver.seconds(19)
        assert harness.scheduler.blocked_until_mono_ns > harness.world.now
        calls_before = len(harness.rest.calls)
        await harness.driver.seconds(
            2
        )  # past the wait: the held requests go and the book asks again
        await harness.driver.seconds(3)
        assert len(harness.rest.calls) > calls_before

    harness = run_with(world, scenario)
    first = harness.rest.calls_for(MANY[0])
    assert len(first) == 2  # the refused call and exactly one more, after the wait
    assert first[1].started_ns - first[0].started_ns >= 20 * S
    held = [call for call in harness.rest.calls if call.symbol != MANY[0]]
    assert all(call.started_ns <= first[0].started_ns + 2 * SPACING_NS for call in held[:1])
    refused = harness.scheduler.counters
    assert refused.failed == 1
    assert (refused.refused, refused.throttled) == (
        (1, 0) if fault is MarketRestFault.BUDGET_REFUSED else (0, 1)
    )
    assert harness.world.sync.counters.snapshot_faults == {fault.value: 1}
    # the refusal is not an anomaly of the book
    assert harness.world.sync.counters.desyncs == {}


def test_a_refusal_with_no_wait_uses_the_default_wait() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        harness.rest.serve(BTC, refusal(MarketRestFault.THROTTLED), snapshot(100))
        await harness.driver.seconds(1)
        blocked = harness.scheduler.blocked_until_mono_ns
        assert blocked - harness.world.now > 28 * S
        await harness.driver.seconds(40)

    harness = run_with(world, scenario)
    first, second = harness.rest.calls_for(BTC)
    assert second.started_ns - first.started_ns >= REFUSAL_DEFAULT_WAIT_NS


def test_a_fault_other_than_a_refusal_does_not_block_the_others() -> None:
    world = many_world(2)
    world.sync.link_live(PUBLIC, 1)
    for name in MANY[:2]:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        harness.rest.serve(MANY[0], refusal(MarketRestFault.SERVER_ERROR), snapshot(100))
        harness.rest.serve(MANY[1], snapshot(100))
        await harness.driver.seconds(1)
        assert harness.scheduler.blocked_until_mono_ns == 0
        assert harness.world.sync.facts(MANY[1], harness.world.now).state is BookState.SYNCED  # type: ignore[union-attr]

    run_with(world, scenario)


# --- requests nobody wants ------------------------------------------------------------------------


def test_a_request_for_a_book_that_was_dropped_while_it_waited_costs_no_call() -> None:
    world = many_world(4)
    world.sync.link_live(PUBLIC, 1)
    for name in MANY[:4]:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, MANY[:4])
        await harness.driver.advance(1 * MS)  # the first requests are on their way
        harness.world.sync.set_targets([])  # the watch set is emptied
        await harness.driver.seconds(5)

    harness = run_with(world, scenario)
    assert len(harness.rest.calls) < 4
    assert harness.scheduler.counters.skipped_unwanted >= 1


# --- the loop -------------------------------------------------------------------------------------


class BrokenSource:
    """A source whose poll fails once and whose answer handler fails once."""

    def __init__(self, request: SnapshotRequest) -> None:
        self.request = request
        self.polls = 0
        self.answers = 0

    def poll(self, now_mono_ns: int) -> Sequence[SnapshotRequest]:
        del now_mono_ns
        self.polls += 1
        if self.polls == 1:
            raise RuntimeError("poll bug")
        return (self.request,) if self.polls == 2 else ()

    def is_wanted(self, request: SnapshotRequest) -> bool:
        del request
        return True

    def snapshot_arrived(self, request: SnapshotRequest, outcome: SnapshotOutcome) -> None:
        del request, outcome
        self.answers += 1
        raise RuntimeError("answer bug")


def test_a_bug_in_the_source_is_counted_and_the_loop_goes_on() -> None:
    world = single_world()
    request = SnapshotRequest(
        ticket=1,
        symbol=BTC,
        venue=ContractVenue.USD_M,
        limit=1000,
        link=PUBLIC,
        generation=1,
        attempt=1,
        issued_mono_ns=world.now,
    )
    source = BrokenSource(request)

    async def main() -> None:
        clock = world.world.clock
        waiter = VirtualWaiter(clock)
        driver = Driver(clock, waiter)
        rest = FakeDepthRest(clock, waiter, round_trip_ns=0)
        rest.serve(BTC, snapshot(100))
        scheduler = SnapshotScheduler(rest, clock, waiter)
        task = asyncio.create_task(scheduler.run(source))
        await driver.advance(2 * POLL_NS)
        await driver.advance(2 * POLL_NS)
        assert source.polls >= 4
        assert source.answers == 1
        assert scheduler.counters.crashes == 2
        assert scheduler.crashes.samples[0].startswith("poll: RuntimeError")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run_async(main())


def test_cancelling_the_loop_cancels_the_calls_on_their_way_and_leaves_no_task() -> None:
    world = many_world(4)
    world.sync.link_live(PUBLIC, 1)
    for name in MANY[:4]:
        world.feed(name, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, MANY[:4])
        await harness.driver.advance(100 * MS)
        assert harness.rest.in_flight >= 1  # a call is on its way when the loop is stopped

    harness = run_with(world, scenario, round_trip_s=5)
    assert harness.rest.in_flight == 0  # the cancelled calls ended
    assert harness.world.sync.counters.snapshots_loaded == 0


def test_the_loop_can_be_started_again_after_it_was_stopped() -> None:
    world = single_world()
    world.sync.link_live(PUBLIC, 1)
    world.feed(BTC, 90, 105, 80)

    async def scenario(harness: Harness) -> None:
        serve_all(harness, [BTC])
        await harness.stop()
        await harness.driver.seconds(2)
        assert harness.rest.calls == []
        harness.start()
        await harness.driver.seconds(2)
        assert harness.world.sync.facts(BTC, harness.world.now).state is BookState.SYNCED  # type: ignore[union-attr]

    run_with(world, scenario)


@pytest.mark.parametrize(("slots", "spacing"), [(0, 1), (True, 1), (1, -1), (1, 1.5)])
def test_the_bounds_of_the_scheduler_are_validated(slots: Any, spacing: Any) -> None:
    async def main() -> None:
        world = single_world()
        clock = world.world.clock
        waiter = VirtualWaiter(clock)
        with pytest.raises(ValueError, match="must be"):
            SnapshotScheduler(
                FakeDepthRest(clock, waiter), clock, waiter, max_in_flight=slots, spacing_ns=spacing
            )

    run_async(main())


# --- the hook for rotation ------------------------------------------------------------------------


def hook_for(
    world: SyncWorld, deadline_s: int = 30
) -> tuple[BookGenerationHook, VirtualWaiter, Driver]:
    clock = world.world.clock
    waiter = VirtualWaiter(clock)
    driver = Driver(clock, waiter)
    return BookGenerationHook(world.sync, clock, waiter, deadline_s * S), waiter, driver


def test_prepare_returns_true_when_every_book_of_the_new_generation_is_usable() -> None:
    world = single_world()
    world.build(BTC)

    async def main() -> None:
        hook, waiter, driver = hook_for(world)
        rest = FakeDepthRest(world.world.clock, waiter, round_trip_ns=0)
        rest.serve(BTC, snapshot(305))
        scheduler = SnapshotScheduler(rest, world.world.clock, waiter)
        loop = asyncio.create_task(scheduler.run(world.sync))
        world.feed(BTC, 300, 310, 290, generation=2)
        prepared = asyncio.create_task(hook.prepare(PUBLIC, 2))
        await driver.seconds(3)
        assert prepared.done()
        assert prepared.result() is True
        hook.commit(PUBLIC, 2)
        assert world.sync.generation_state(PUBLIC, 1) is GenerationState.GONE
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)

    run_async(main())


def test_prepare_gives_up_at_the_deadline_and_the_caller_discards() -> None:
    world = single_world()
    world.build(BTC)

    async def main() -> None:
        hook, _, driver = hook_for(world, deadline_s=10)
        world.feed(BTC, 300, 310, 290, generation=2)  # nothing answers the snapshot request
        prepared = asyncio.create_task(hook.prepare(PUBLIC, 2))
        await driver.seconds(9)
        assert not prepared.done()
        await driver.seconds(2)
        assert prepared.done()
        assert prepared.result() is False
        hook.discard(PUBLIC, 2)
        assert world.sync.generation_state(PUBLIC, 2) is GenerationState.GONE
        assert world.sync.generation_state(PUBLIC, 1) is GenerationState.READY

    run_async(main())


def test_prepare_for_a_link_without_books_returns_at_once() -> None:
    world = single_world()

    async def main() -> None:
        hook, _, _ = hook_for(world)
        assert await hook.prepare("fstream/market", 2) is True

    run_async(main())


def test_the_hook_refuses_a_zero_deadline() -> None:
    world = single_world()
    with pytest.raises(ValueError, match="deadline_ns"):
        BookGenerationHook(world.sync, world.world.clock, None, 0)  # type: ignore[arg-type]
    assert isinstance(world.sync, BookSynchroniser)
    assert ETH == "ETHUSDT"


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


def test_a_request_that_waited_for_its_turn_does_not_start_inside_a_refusal() -> None:
    """Two requests queue behind one slot; the first is answered 429 with 20 s; the second waits."""
    world = single_world()

    async def main() -> None:
        clock = world.world.clock
        waiter = VirtualWaiter(clock)
        driver = Driver(clock, waiter)
        rest = FakeDepthRest(clock, waiter, round_trip_ns=0)
        rest.serve(BTC, refusal(MarketRestFault.THROTTLED, 20), snapshot(100))
        scheduler = SnapshotScheduler(rest, clock, waiter, max_in_flight=1)

        def request(ticket: int) -> SnapshotRequest:
            return SnapshotRequest(
                ticket=ticket,
                symbol=BTC,
                venue=ContractVenue.USD_M,
                limit=1000,
                link=PUBLIC,
                generation=1,
                attempt=1,
                issued_mono_ns=clock.monotonic_ns(),
            )

        first = asyncio.create_task(scheduler.fetch(request(1), lambda _r: True))
        second = asyncio.create_task(scheduler.fetch(request(2), lambda _r: True))
        await driver.seconds(19)
        assert first.done()
        outcome = first.result()
        assert outcome is not None
        assert outcome.fault is MarketRestFault.THROTTLED
        assert len(rest.calls) == 1  # the second request has not gone out
        assert not second.done()
        await driver.seconds(2)
        assert second.done()
        assert len(rest.calls) == 2
        assert rest.calls[1].started_ns - rest.calls[0].started_ns >= 20 * S

    run_async(main())


def test_prepare_of_a_generation_that_cannot_exist_is_false() -> None:
    world = single_world()
    world.build(BTC)

    async def main() -> None:
        hook, _, _ = hook_for(world)
        assert await hook.prepare(PUBLIC, 0) is False  # older than the active connection

    run_async(main())
