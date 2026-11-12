"""The candle keeper (Phase 3, task T14): the shell that runs the store's reads and the bootstrap.

On virtual time (``Driver`` moves a ``ManualClock`` from deadline to deadline) and the synthetic
exchange of ``candlekit``: the keeper polls the store every second, runs at most two small reads at
the same time, holds everything back while the pool says wait, loads the history of the symbols it
tracks without being asked, and leaves nothing behind when it is cancelled.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.candlekit import (
    DAY_START_MS,
    HOUR,
    MINUTE,
    SYMBOL,
    TICK,
    KlineCall,
    KlineExchange,
    Rig,
    make_history_settings,
    make_rig,
)
from tests.unit.marketdata.hubkit import Driver, VirtualWaiter
from tests.unit.marketdata.support import run_async
from trader.marketdata.candle_keeper import MAX_READS, POLL_NS, CandleKeeper
from trader.marketdata.history import HistoryReport
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import MarketRestError, MarketRestFault

Q = DAY_START_MS + 8 * HOUR  # 08:00:00 UTC
S = NS_PER_S
MS = NS_PER_MS


@dataclass
class World:
    rig: Rig
    waiter: VirtualWaiter
    driver: Driver
    keeper: CandleKeeper

    @property
    def exchange(self) -> KlineExchange:
        return self.rig.exchange

    async def at(self, exchange_ms: int) -> None:
        """Move virtual time to the exchange time (never backwards)."""
        await self.driver.advance((exchange_ms - self.exchange.now_ms) * MS)

    async def minute(self, open_ms: int, *, skip: bool = False) -> None:
        """Let the minute at ``open_ms`` close and, unless ``skip``, deliver its message."""
        await self.at(open_ms + MINUTE - 1 + 1_000)
        if not skip:
            self.rig.feed(open_ms)


def make_world(
    *,
    symbols: tuple[str, ...] = (SYMBOL,),
    start_ms: int = Q,
    delay_ms: int = 200,
    bootstrapped: bool = True,
    rest: Callable[[KlineExchange], object] | None = None,
) -> World:
    rig = make_rig(symbols=symbols, start_ms=start_ms)
    waiter = VirtualWaiter(rig.clock)
    rig.exchange.waiter = waiter
    rig.exchange.delay_ns = delay_ms * MS
    if bootstrapped:
        for symbol in symbols:
            rig.store.mark_bootstrapped(symbol)
    source = rig.exchange if rest is None else rest(rig.exchange)
    keeper = CandleKeeper(
        rig.store,
        source,  # type: ignore[arg-type]
        rig.clock,
        waiter,
        rig.exchange_now,
        make_history_settings(),
    )
    return World(rig, waiter, Driver(rig.clock, waiter), keeper)


def run_keeper(world: World, scenario: Callable[[], Awaitable[None]]) -> None:
    """Run ``scenario`` with the keeper running, then stop the keeper and check nothing is left."""

    async def main() -> None:
        task = asyncio.ensure_future(world.keeper.run())
        try:
            await scenario()
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        await world.driver.settle()
        assert world.keeper.live_tasks == 0
        assert world.rig.store.in_flight() == 0
        assert len(asyncio.all_tasks()) == 1

    run_async(main())


def reads_of(world: World, timeframe: Timeframe) -> list[KlineCall]:
    return [call for call in world.exchange.calls if call.timeframe == timeframe.value]


# --- the small reads -----------------------------------------------------------------------------


def test_a_minute_the_stream_missed_is_read_by_the_keeper_without_a_command() -> None:
    world = make_world()

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 5)
        await world.driver.seconds(3)
        coverage = world.rig.store.coverage(SYMBOL, Timeframe.M1)
        assert coverage is not None
        assert (coverage.count, coverage.gaps) == (10, ())
        calls = reads_of(world, Timeframe.M1)
        assert [(c.limit, c.end_ms) for c in calls] == [(2, Q + 6 * MINUTE - 1)]
        assert world.keeper.counters.reads_done == 1

    run_keeper(world, scenario)


def test_at_most_two_small_reads_are_on_their_way_at_the_same_time() -> None:
    symbols = tuple(f"S{n}USDT" for n in range(6))
    world = make_world(symbols=symbols, delay_ms=1_500)

    async def scenario() -> None:
        # six symbols with the same hole: feed their minutes by hand, at the right time
        await world.at(Q + 10 * MINUTE + 1_000)
        for symbol in symbols:
            for n in range(10):
                if n != 5:
                    world.rig.feed(Q + n * MINUTE, symbol=symbol)
        await world.driver.seconds(20)
        assert world.exchange.high_water == MAX_READS == 2
        for symbol in symbols:
            coverage = world.rig.store.coverage(symbol, Timeframe.M1)
            assert coverage is not None
            assert (coverage.count, coverage.gaps) == (10, ())
        assert world.keeper.counters.reads_done == 6

    run_keeper(world, scenario)


def test_nothing_is_read_while_the_pool_says_wait() -> None:
    world = make_world()
    world.exchange.failures = [
        MarketRestError(MarketRestFault.THROTTLED, "x", retry_after_ns=40 * S)
    ]

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 5)
        await world.driver.seconds(2)
        first = world.exchange.calls[0].at_mono_ns
        blocked_until = world.keeper.blocked_until_mono_ns
        assert blocked_until >= first + 40 * S
        await world.driver.seconds(60)
        later = [c for c in world.exchange.calls if c.at_mono_ns > first]
        assert later, "the read is tried again after the wait"
        assert all(c.at_mono_ns >= blocked_until for c in later)
        assert world.keeper.counters.pool_waits >= 1
        assert world.keeper.counters.reads_failed == 1

    run_keeper(world, scenario)


def test_a_banned_ip_without_a_wait_holds_the_keeper_back_two_minutes() -> None:
    world = make_world()
    world.exchange.failures = [MarketRestError(MarketRestFault.BANNED, "x")]

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 5)
        await world.driver.seconds(2)
        first = world.exchange.calls[0].at_mono_ns
        assert world.keeper.blocked_until_mono_ns >= first + 120 * S

    run_keeper(world, scenario)


def test_a_429_without_a_wait_holds_the_keeper_back_thirty_seconds() -> None:
    """Review B-18 (T14-78): only the 418 default was pinned; a 429 waits 30 s, not 3 s."""
    world = make_world()
    world.exchange.failures = [MarketRestError(MarketRestFault.THROTTLED, "x")]

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 5)
        await world.driver.seconds(2)
        first = world.exchange.calls[0].at_mono_ns
        assert first + 30 * S <= world.keeper.blocked_until_mono_ns <= first + 31 * S

    run_keeper(world, scenario)


def test_a_short_block_never_shortens_a_longer_one() -> None:
    """Review B-18 (T14-86): the same never-shorten rule as the snapshots and the reconciler."""
    world = make_world()
    start = world.rig.clock.monotonic_ns()
    world.keeper._block(60 * S)
    world.keeper._block(1 * S)
    assert world.keeper.blocked_until_mono_ns == start + 60 * S
    world.keeper._block(90 * S)
    assert world.keeper.blocked_until_mono_ns == start + 90 * S  # a longer one does extend it


def test_an_unexpected_error_in_a_read_is_counted_and_the_read_is_not_lost() -> None:
    class Flaky:
        def __init__(self, inner: KlineExchange) -> None:
            self.inner = inner
            self.blown = False

        async def fetch_klines(
            self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
        ) -> KlinePage:
            if not self.blown:
                self.blown = True
                raise RuntimeError("a bug in the client")
            return await self.inner.fetch_klines(venue, symbol, timeframe, limit, end_ms)

    world = make_world(rest=Flaky)

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 5)
        await world.driver.seconds(10)
        counters = world.keeper.counters
        assert counters.crashes == 1
        assert counters.crash_samples == ("read: RuntimeError",)
        coverage = world.rig.store.coverage(SYMBOL, Timeframe.M1)
        assert coverage is not None
        assert coverage.gaps == ()  # tried again after the store's backoff and mended

    run_keeper(world, scenario)


def test_an_answer_the_store_cannot_apply_is_counted_and_the_read_is_handed_back() -> None:
    class Garbage:
        def __init__(self, inner: KlineExchange) -> None:
            self.inner = inner

        async def fetch_klines(
            self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
        ) -> object:
            del venue, symbol, timeframe, limit, end_ms
            return object()

    world = make_world(rest=Garbage)

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 9)
        await world.driver.seconds(12)
        counters = world.keeper.counters
        assert counters.crashes >= 1
        assert counters.crash_samples == ("complete: AttributeError",)
        assert world.rig.store.in_flight() <= 1  # handed back, and asked again at the next tick

    run_keeper(world, scenario)


def test_a_cancelled_keeper_gives_its_reads_back_and_leaves_no_task() -> None:
    world = make_world(delay_ms=5_000)

    async def scenario() -> None:
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 9)  # the last minute never comes
        await world.driver.seconds(10)  # it is overdue after 8 s; the look-up takes five more
        assert world.rig.store.in_flight() == 1
        assert world.keeper.live_tasks == 1

    run_keeper(world, scenario)  # checks live_tasks, in_flight and all_tasks after the cancel


# --- the history of a symbol the hub has just started to watch -----------------------------------


def test_the_history_of_tracked_symbols_is_loaded_without_being_asked() -> None:
    symbols = ("AAAUSDT", "BBBUSDT")
    world = make_world(symbols=symbols, start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)

    async def scenario() -> None:
        await world.driver.seconds(30)
        calls = world.exchange.calls
        assert len(calls) == 2 * 14  # 8 frames, the decision frames 6, 2 and 1 pages deep
        assert sum(c.weight for c in calls) == 56
        assert {c.limit for c in calls} == {499}
        assert world.rig.store.needs_history() == ()
        counters = world.keeper.counters
        assert (counters.bootstraps_started, counters.bootstraps_complete) == (1, 1)
        assert (counters.bootstrap_pages, counters.bootstrap_weight) == (28, 56)
        report = world.keeper.last_report
        assert report is not None
        assert report.complete
        for symbol in symbols:
            assert world.rig.store.count(symbol, Timeframe.M15) == 2_994
            assert world.rig.store.count(symbol, Timeframe.H1) == 998
        assert world.rig.store.is_bootstrapped("AAAUSDT")

    run_keeper(world, scenario)


def test_no_bootstrap_starts_before_the_exchange_time_is_usable() -> None:
    world = make_world(start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)
    world.rig.usable = False

    async def scenario() -> None:
        await world.driver.seconds(10)
        assert world.exchange.calls == []
        assert world.keeper.counters.clock_unusable >= 5
        world.rig.usable = True
        await world.driver.seconds(20)
        assert len(world.exchange.calls) == 14
        assert world.rig.store.needs_history() == ()

    run_keeper(world, scenario)


def test_a_bootstrap_that_failed_is_tried_again_later_with_a_longer_wait_each_time() -> None:
    world = make_world(start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)
    world.exchange.broken = MarketRestError(MarketRestFault.SERVER_ERROR, "x")

    async def scenario() -> None:
        started = [world.keeper.counters.bootstraps_started]
        # a run takes about 14 s (three tries of a page); the waits after it are 30, 60 and 120 s
        for seconds in (40, 60, 15, 10, 110, 25):
            await world.driver.seconds(seconds)
            started.append(world.keeper.counters.bootstraps_started)
        assert started == [0, 1, 2, 2, 3, 3, 4]
        assert world.keeper.counters.bootstraps_partial == 3
        assert world.rig.store.needs_history() == (SYMBOL,)

    run_keeper(world, scenario)


def test_a_429_in_the_bootstrap_holds_the_keeper_back_for_what_the_exchange_said() -> None:
    world = make_world(start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)
    world.exchange.fail_at = {
        2: MarketRestError(MarketRestFault.THROTTLED, "x", retry_after_ns=90 * S)
    }

    async def scenario() -> None:
        await world.driver.seconds(5)
        stopped_at = world.exchange.calls[-1].at_mono_ns
        count = len(world.exchange.calls)
        assert count <= 6
        await world.driver.seconds(80)
        assert len(world.exchange.calls) == count  # nothing for the 90 seconds named
        await world.driver.seconds(30)
        assert world.exchange.calls[count].at_mono_ns >= stopped_at + 90 * S
        assert world.keeper.last_report is not None
        assert world.keeper.counters.bootstraps_started >= 2

    run_keeper(world, scenario)


def test_only_the_symbols_the_bootstrap_finished_are_marked() -> None:
    class Picky:
        def __init__(self, inner: KlineExchange) -> None:
            self.inner = inner

        async def fetch_klines(
            self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
        ) -> KlinePage:
            if symbol == "BADUSDT":
                raise MarketRestError(MarketRestFault.REJECTED, "invalid symbol")
            return await self.inner.fetch_klines(venue, symbol, timeframe, limit, end_ms)

    world = make_world(
        symbols=("GOODUSDT", "BADUSDT"),
        start_ms=Q + 7 * MINUTE + 30_000,
        bootstrapped=False,
        rest=Picky,
    )

    async def scenario() -> None:
        await world.driver.seconds(30)
        assert world.rig.store.is_bootstrapped("GOODUSDT")
        assert not world.rig.store.is_bootstrapped("BADUSDT")
        assert world.rig.store.needs_history() == ("BADUSDT",)
        assert world.keeper.counters.bootstraps_partial == 1

    run_keeper(world, scenario)


def test_a_symbol_that_is_tracked_later_is_bootstrapped_on_its_own() -> None:
    world = make_world(start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)

    async def scenario() -> None:
        await world.driver.seconds(20)
        assert world.rig.store.needs_history() == ()
        world.rig.store.track("LATERUSDT", ContractVenue.USD_M, TICK)
        await world.driver.seconds(20)
        assert world.rig.store.needs_history() == ()
        assert world.keeper.counters.bootstraps_started == 2
        assert {c.symbol for c in world.exchange.calls} == {SYMBOL, "LATERUSDT"}
        pages = [c for c in world.exchange.calls if c.symbol == "LATERUSDT" and c.limit == 499]
        assert len(pages) == 14

    run_keeper(world, scenario)


def test_the_keeper_polls_once_a_second() -> None:
    assert POLL_NS == S
    assert MAX_READS == 2


@pytest.mark.parametrize("already_done", [True, False])
def test_shutdown_retrieves_original_bootstrap_failure_even_if_already_done(
    *, already_done: bool
) -> None:
    async def scenario() -> None:
        world = make_world(bootstrapped=False)
        entered, terminal = asyncio.Event(), asyncio.Event()
        failure = RuntimeError("original bootstrap failure")

        async def bootstrap() -> HistoryReport:
            entered.set()
            if already_done:
                raise failure
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise failure from None
            raise AssertionError("the original bootstrap must fail or be cancelled")

        owned = asyncio.create_task(bootstrap())
        owned.add_done_callback(lambda _task: terminal.set())
        world.keeper._boot_task = owned
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
                if already_done:
                    await terminal.wait()
                await world.keeper._end_tasks()
            assert owned.done()
            assert not owned.cancelled()
            # Observe CPython's original Task flag BEFORE the test retrieves the
            # exception: calling exception() first would hide the owner's defect.
            assert object.__getattribute__(owned, "_log_traceback") is False
            assert owned.exception() is failure
            assert world.keeper.counters.crashes == 1
            assert world.keeper.counters.crash_samples == ("bootstrap: RuntimeError",)
            assert world.keeper._boot_failures == 1
            assert not world.keeper.bootstrapping
            assert world.keeper.live_tasks == 0
            assert world.rig.store.needs_history() == (SYMBOL,)
            await world.keeper._end_tasks()
            assert world.keeper.counters.crashes == 1
        finally:
            if not owned.done():
                owned.cancel()
            await asyncio.gather(owned, return_exceptions=True)

    run_async(scenario())


def test_shutdown_retains_original_read_until_abandoned_despite_repeated_owner_cancel() -> None:
    async def scenario() -> None:
        entered, cancelling, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        class RetainedRead:
            def __init__(self, inner: KlineExchange) -> None:
                self.inner = inner

            async def fetch_klines(
                self,
                venue: ContractVenue,
                symbol: str,
                timeframe: str,
                limit: int,
                end_ms: int | None,
            ) -> KlinePage:
                del venue, symbol, timeframe, limit, end_ms
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cancelling.set()
                    await release.wait()
                    raise
                raise AssertionError("the retained read must be cancelled")

        world = make_world(rest=RetainedRead)
        for n in range(10):
            await world.minute(Q + n * MINUTE, skip=n == 9)
        await world.driver.seconds(10)
        world.keeper._start_reads(world.rig.clock.monotonic_ns())
        assert len(world.keeper._reads) == 1
        owned = next(iter(world.keeper._reads))
        shutdown: asyncio.Task[None] | None = None
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
                shutdown = asyncio.create_task(world.keeper._end_tasks())
                await cancelling.wait()
                shutdown.cancel("original shutdown cancellation")
                await asyncio.sleep(0)
                shutdown.cancel("later shutdown cancellation")
                await asyncio.sleep(0)
                assert not shutdown.done()
                assert not owned.done()
                assert owned in world.keeper._reads
                assert world.keeper.live_tasks == 1
                assert world.rig.store.in_flight() == 1
                release.set()
                with pytest.raises(asyncio.CancelledError, match="original shutdown cancellation"):
                    await shutdown
            assert owned.cancelled()
            assert world.keeper._reads == set()
            assert world.keeper.live_tasks == 0
            assert world.rig.store.in_flight() == 0
            assert world.keeper.counters.crashes == 0
        finally:
            release.set()
            if not owned.done():
                owned.cancel()
            await asyncio.gather(owned, return_exceptions=True)
            if shutdown is not None:
                await asyncio.gather(shutdown, return_exceptions=True)

    run_async(scenario())


def test_read_completion_observes_an_escaped_owned_fault_once_before_discard() -> None:
    async def scenario() -> None:
        world = make_world()
        terminal = asyncio.Event()
        failure = RuntimeError("original escaped read failure")

        async def failed_read() -> None:
            raise failure

        owned = asyncio.create_task(failed_read())
        world.keeper._reads.add(owned)
        owned.add_done_callback(world.keeper._reap_read)
        owned.add_done_callback(lambda _task: terminal.set())
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await terminal.wait()
            assert owned not in world.keeper._reads
            assert object.__getattribute__(owned, "_log_traceback") is False
            assert owned.exception() is failure
            assert world.keeper.counters.crashes == 1
            assert world.keeper.counters.crash_samples == ("read task: RuntimeError",)
            world.keeper._reap_read(owned)
            await world.keeper._end_tasks()
            assert world.keeper.counters.crashes == 1
            assert world.keeper.live_tasks == 0
        finally:
            if not owned.done():
                owned.cancel()
            await asyncio.gather(owned, return_exceptions=True)

    run_async(scenario())


def test_shutdown_keeps_a_completed_original_bootstrap_report_and_store_completion() -> None:
    async def scenario() -> None:
        world = make_world(bootstrapped=False)
        world.keeper._maybe_bootstrap(world.rig.clock.monotonic_ns())
        owned = world.keeper._boot_task
        assert owned is not None
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await world.driver.seconds(30)
                assert owned.done()
                before_report = world.keeper.last_report
                assert before_report is None
                await world.keeper._end_tasks()
            report = owned.result()
            assert world.keeper.last_report is report
            assert report.complete
            assert world.keeper.counters.bootstrap_pages == 14
            assert world.keeper.counters.bootstraps_complete == 1
            assert world.rig.store.needs_history() == ()
            assert not world.keeper.bootstrapping
            assert world.keeper.live_tasks == 0
        finally:
            if not owned.done():
                owned.cancel()
            await asyncio.gather(owned, return_exceptions=True)

    run_async(scenario())
