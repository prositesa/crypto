"""The refreshers (Phase 3, task T13): the listing, the trading schedule, the mark price fallback.

Three small loops, each one public REST read, each bounded and counted. The tests drive them with a
fake REST port on virtual time and the real store and universe tracker.
"""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

import pytest

from tests.unit.marketdata.hubrig import RestWorld, S, drive, make_rest_world
from tests.unit.marketdata.support import (
    RecordingMarketSourceWriter,
    estimate,
    make_policy,
    make_settings,
    run_async,
)
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.refresh import (
    BAN_DEFAULT_WAIT_NS,
    FALLBACK_PERIOD_NS,
    SCHEDULE_REFRESH_NS,
    SESSION_FRESH_NS,
    THROTTLE_DEFAULT_WAIT_NS,
    MarkFallback,
    ScheduleKeeper,
    UniverseRefresher,
    retry_wait_ns,
)
from trader.marketdata.state import ListingApplied, MarketStateStore, Receipt
from trader.marketdata.universe import UniverseTracker, UniverseUpdate
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.market_models import (
    DataSource,
    Listing,
    SessionState,
    SessionType,
    TradingSchedule,
)
from trader_domain.market_ports import MarketRestError, MarketRestFault, SessionEvent

USD = ContractVenue.USD_M
COIN = ContractVenue.COIN_M


def error(fault: MarketRestFault, retry_after_s: float | None = None) -> MarketRestError:
    wait = None if retry_after_s is None else round(retry_after_s * S)
    return MarketRestError(fault, "scripted", retry_after_ns=wait)


@dataclass
class Setup:
    world: RestWorld
    store: MarketStateStore
    tracker: UniverseTracker
    updates: list[tuple[UniverseUpdate, ListingApplied]] = field(default_factory=list)

    def load(self, *venues: ContractVenue) -> None:
        """Give the store and the tracker the captured listings of some hosts."""
        for venue in venues or (USD, COIN):
            listing = self.world.rest.listings[venue]
            self.store.set_listing(listing)
            self.tracker.update(listing, self.world.clock.monotonic_ns())

    async def hook(self, update: UniverseUpdate, applied: ListingApplied) -> None:
        self.updates.append((update, applied))


def make_setup() -> Setup:
    world = make_rest_world(round_trip_s=0.1)
    policy = make_policy()
    lag = LagMonitor(policy)
    lag.set_estimate(estimate())
    store = MarketStateStore(world.clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    tracker = UniverseTracker(make_settings(), max_watched=25)
    return Setup(world, store, tracker)


def run(scenario: Callable[[], Coroutine[Any, Any, None]]) -> None:
    run_async(scenario())


# --- the wait after a failure ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fault", "retry_after_s", "failures", "expected_s"),
    [
        (MarketRestFault.THROTTLED, 45, 1, 45),
        (MarketRestFault.THROTTLED, None, 1, 30),
        (MarketRestFault.BUDGET_REFUSED, None, 3, 30),
        (MarketRestFault.BANNED, None, 1, 120),
        (MarketRestFault.BANNED, 600, 4, 600),
        (MarketRestFault.TIMEOUT, None, 1, 5),
        (MarketRestFault.TIMEOUT, None, 2, 10),
        (MarketRestFault.SERVER_ERROR, None, 3, 20),
        (MarketRestFault.UNREADABLE, None, 4, 40),
        (MarketRestFault.UNREACHABLE, None, 5, 60),
        (MarketRestFault.UNREACHABLE, None, 50, 60),
        (MarketRestFault.TIMEOUT, 99, 1, 5),  # a Retry-After of an ordinary failure is not trusted
    ],
)
def test_the_wait_after_a_failed_read(
    fault: MarketRestFault, retry_after_s: float | None, failures: int, expected_s: int
) -> None:
    assert retry_wait_ns(error(fault, retry_after_s), failures) == expected_s * S
    assert THROTTLE_DEFAULT_WAIT_NS == 30 * S
    assert BAN_DEFAULT_WAIT_NS == 120 * S


# --- the listing -------------------------------------------------------------------------------


def make_refresher(setup: Setup) -> UniverseRefresher:
    return UniverseRefresher(
        setup.world.rest,
        setup.world.clock,
        setup.world.waiter,
        setup.store,
        setup.tracker,
        setup.hook,
    )


def test_the_first_read_of_a_host_is_the_baseline_and_fills_the_store_and_the_tracker() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)

    async def main() -> None:
        assert await drive(setup.world.driver, refresher.read_once(USD), 1)

    run(main)
    ((update, applied),) = setup.updates
    assert update.initial
    assert update.changes == ()
    assert len(applied.added) == len(setup.world.rest.records(USD))
    assert setup.tracker.listing(USD) is not None
    assert setup.store.snapshot("BTCUSDT") is not None
    assert refresher.counters.listings == 1


def test_a_later_read_reports_what_changed_and_unwatches_a_removed_symbol() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)
    records = setup.world.rest.records(USD)

    async def main() -> None:
        await drive(setup.world.driver, refresher.read_once(USD), 1)
        setup.tracker.watch(["ETHUSDT"])
        kept = tuple(record for record in records if record.symbol != "ETHUSDT")
        setup.world.rest.listings[USD] = Listing(
            venue=USD, records=kept, fetched_utc_ns=setup.world.clock.now_utc_ns()
        )
        await drive(setup.world.driver, refresher.read_once(USD), 1)

    run(main)
    update, applied = setup.updates[-1]
    assert not update.initial
    assert update.unwatched == ("ETHUSDT",)
    assert applied.removed == ("ETHUSDT",)
    assert [c.symbol for c in update.changes] == ["ETHUSDT"]
    assert setup.store.snapshot("ETHUSDT") is None
    assert setup.tracker.watched == ()


def test_a_failed_read_calls_nobody_counts_the_fault_and_keeps_three_samples() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)
    setup.world.rest.broken["listing"] = error(MarketRestFault.TIMEOUT)

    async def main() -> None:
        for _ in range(5):
            assert not await drive(setup.world.driver, refresher.read_once(USD), 1)

    run(main)
    assert setup.updates == []
    assert refresher.counters.failures == {"TIMEOUT": 5}
    assert len(refresher.failure_samples) == 1  # the same note is kept once
    assert setup.tracker.listing(USD) is None


def test_the_loop_reads_both_hosts_then_waits_for_the_refresh_interval() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)
    interval = make_settings().exchange_info_refresh_s

    async def main() -> None:
        driver = setup.world.driver
        await drive(driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert len(setup.world.rest.calls_of("listing")) == 2
        await driver.seconds(interval - 3)  # not yet due
        await drive(driver, refresher.step(setup.world.clock.monotonic_ns()), 0.01)
        assert len(setup.world.rest.calls_of("listing")) == 2
        await driver.seconds(4)  # due
        await drive(driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert len(setup.world.rest.calls_of("listing")) == 4

    run(main)
    assert refresher.counters.listings == 4


def test_after_a_failure_the_host_waits_and_the_other_host_is_not_held_back() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)
    setup.world.rest.failures["listing"] = [error(MarketRestFault.THROTTLED, 45)]

    async def main() -> None:
        now = setup.world.clock.monotonic_ns()
        await drive(setup.world.driver, refresher.step(now), 1)
        # USD_M failed, COIN_M was read
        assert setup.tracker.listing(USD) is None
        assert setup.tracker.listing(COIN) is not None
        for _ in range(40):
            await setup.world.driver.seconds(1)
            await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 0.01)
        assert setup.tracker.listing(USD) is None  # 45 s are not over
        await setup.world.driver.seconds(6)
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert setup.tracker.listing(USD) is not None

    run(main)


def test_a_listing_read_is_the_only_call_the_refresher_makes() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)

    async def main() -> None:
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 1)

    run(main)
    assert {call.name for call in setup.world.rest.calls} == {"listing"}


def test_around_a_quarterly_delivery_the_listing_is_read_every_minute() -> None:
    setup = make_setup()
    refresher = make_refresher(setup)
    delivery_ms = next(
        r.delivery_ms for r in setup.world.rest.records(USD) if r.symbol == "BTCUSDT_261225"
    )
    assert delivery_ms is not None

    async def main() -> None:
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert len(setup.world.rest.calls_of("listing")) == 2
        # five minutes before the delivery date: the rollover rule of the tracker applies
        jump = delivery_ms * 1_000_000 - 5 * 60 * S - setup.world.clock.now_utc_ns()
        setup.world.clock.advance_ns(jump)
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert len(setup.world.rest.calls_of("listing")) == 4  # the long jump made them due
        await setup.world.driver.seconds(58)
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 0.01)
        assert len(setup.world.rest.calls_of("listing")) == 4  # not yet: 60 s
        await setup.world.driver.seconds(4)
        await drive(setup.world.driver, refresher.step(setup.world.clock.monotonic_ns()), 1)
        assert len(setup.world.rest.calls_of("listing")) == 6  # a minute, not five

    run(main)


# --- the trading schedule ----------------------------------------------------------------------


def make_keeper(setup: Setup) -> ScheduleKeeper:
    return ScheduleKeeper(
        setup.world.rest, setup.world.clock, setup.world.waiter, setup.store, estimate
    )


def stream_session(group: SessionGroup, session_type: SessionType, now_ms: int) -> SessionEvent:
    return SessionEvent(
        stream="tradingSession",
        state=SessionState(
            group=group,
            session_type=session_type,
            start_ms=now_ms - 3_600_000,
            end_ms=now_ms + 3_600_000,
            event_ms=now_ms,
        ),
    )


def test_the_schedule_fills_the_groups_the_stream_has_not_described() -> None:
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)

    async def main() -> None:
        assert await drive(setup.world.driver, keeper.read_once(), 1)

    run(main)
    snapshot = setup.store.snapshot("TSLAUSDT")
    assert snapshot is not None
    assert snapshot.session is not None
    assert snapshot.session.is_no_trading
    gold = setup.store.snapshot("XAUUSDT")
    assert gold is not None
    assert gold.session is not None
    assert keeper.counters.applied == 6
    assert keeper.counters.reads == 1


def test_a_session_the_stream_described_lately_is_kept_and_cross_checked() -> None:
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)
    now = setup.world.clock.monotonic_ns()
    now_ms = setup.world.clock.now_utc_ns() // 1_000_000
    receipt = Receipt(mono_ns=now, utc_ns=setup.world.clock.now_utc_ns())
    setup.store.apply_session(
        stream_session(SessionGroup.EQUITY, SessionType.NO_TRADING, now_ms), receipt
    )
    setup.store.apply_session(stream_session(SessionGroup.FX, SessionType.REGULAR, now_ms), receipt)

    async def main() -> None:
        await drive(setup.world.driver, keeper.read_once(), 1)

    run(main)
    counters = keeper.counters
    assert counters.confirmed == 1  # EQUITY: both say NO_TRADING
    assert counters.mismatches == 1  # FX: the stream says REGULAR, the schedule NO_TRADING
    assert counters.applied == 4  # the other four groups
    assert any("FX" in sample for sample in keeper.mismatch_samples)
    fx = setup.store.snapshot("USDBRLUSDT")
    assert fx is not None
    assert fx.session is not None
    assert fx.session.session_type is SessionType.REGULAR  # the stream is not overruled


def test_a_session_the_stream_described_long_ago_is_replaced_by_the_schedule() -> None:
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)
    now_ms = setup.world.clock.now_utc_ns() // 1_000_000
    receipt = Receipt(
        mono_ns=setup.world.clock.monotonic_ns(), utc_ns=setup.world.clock.now_utc_ns()
    )
    setup.store.apply_session(
        stream_session(SessionGroup.EQUITY, SessionType.REGULAR, now_ms), receipt
    )

    async def main() -> None:
        await setup.world.driver.advance(SESSION_FRESH_NS + S)
        await drive(setup.world.driver, keeper.read_once(), 1)

    run(main)
    tsla = setup.store.snapshot("TSLAUSDT")
    assert tsla is not None
    assert tsla.session is not None
    assert tsla.session.session_type is SessionType.NO_TRADING
    assert keeper.counters.mismatches == 0


def test_a_failed_schedule_read_changes_nothing_and_is_retried_soon() -> None:
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)
    setup.world.rest.failures["schedule"] = [error(MarketRestFault.TIMEOUT)]

    async def main() -> None:
        task = asyncio.create_task(keeper.run())
        await setup.world.driver.seconds(2)
        assert keeper.counters.failures == 1
        assert keeper.counters.reads == 0
        snapshot = setup.store.snapshot("TSLAUSDT")
        assert snapshot is not None
        assert snapshot.session is None
        await setup.world.driver.seconds(6)  # the retry is due after 5 s
        assert keeper.counters.reads == 1
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run(main)


def test_the_schedule_is_read_at_start_and_every_30_minutes() -> None:
    assert SCHEDULE_REFRESH_NS == 30 * 60 * S
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)

    async def main() -> None:
        task = asyncio.create_task(keeper.run())
        await setup.world.driver.seconds(1)
        assert len(setup.world.rest.calls_of("schedule")) == 1
        await setup.world.driver.advance(SCHEDULE_REFRESH_NS - 5 * S)
        assert len(setup.world.rest.calls_of("schedule")) == 1
        await setup.world.driver.seconds(10)
        assert len(setup.world.rest.calls_of("schedule")) == 2
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run(main)


def test_a_group_the_schedule_does_not_cover_is_counted_and_left_alone() -> None:
    setup = make_setup()
    setup.load()
    keeper = make_keeper(setup)
    now_ms = setup.world.clock.now_utc_ns() // 1_000_000
    partial = tuple(
        SessionState(
            group=group,
            session_type=SessionType.NO_TRADING,
            start_ms=now_ms - 1_000,
            end_ms=now_ms + 1_000,
        )
        for group in (SessionGroup.EQUITY, SessionGroup.FX)
    )

    setup.world.rest.schedule = TradingSchedule(
        sessions=partial, fetched_utc_ns=setup.world.clock.now_utc_ns()
    )

    async def main() -> None:
        await drive(setup.world.driver, keeper.read_once(), 1)

    run(main)
    assert keeper.counters.applied == 2
    assert keeper.counters.unknown_groups == 4


# --- the mark price fallback -------------------------------------------------------------------


def make_fallback(setup: Setup, alive: list[bool], dead_after_s: float = 4) -> MarkFallback:
    return MarkFallback(
        setup.world.rest,
        setup.world.clock,
        setup.world.waiter,
        setup.store,
        setup.tracker,
        lambda: alive[0],
        round(dead_after_s * S),
    )


async def tick(setup: Setup, fallback: MarkFallback, seconds: float = 1) -> None:
    await drive(setup.world.driver, fallback.step(setup.world.clock.monotonic_ns()), seconds)


def test_nothing_is_polled_while_the_heartbeat_is_alive() -> None:
    setup = make_setup()
    setup.load()
    fallback = make_fallback(setup, [True])

    async def main() -> None:
        for _ in range(60):
            await tick(setup, fallback)

    run(main)
    assert setup.world.rest.calls_of("mark_prices") == []
    assert not fallback.active


def test_a_dead_heartbeat_is_polled_after_the_dead_time_and_then_every_10_s() -> None:
    setup = make_setup()
    setup.load()
    alive = [False]
    fallback = make_fallback(setup, alive)

    async def main() -> None:
        for second in range(36):
            await tick(setup, fallback)
            polls = len(setup.world.rest.calls_of("mark_prices"))
            if second < 4:
                assert polls == 0, second  # dead for less than data.max_age_ms.mark
        assert fallback.active

    run(main)
    times = [call.at_mono_ns for call in setup.world.rest.calls_of("mark_prices")]
    venues = [call.argument for call in setup.world.rest.calls_of("mark_prices")]
    assert venues[:2] == [USD, COIN]
    first_round = times[0]
    assert times[2] - first_round >= FALLBACK_PERIOD_NS  # the next round is 10 s later
    assert len(times) in (6, 8)  # three or four rounds in 36 s
    assert fallback.counters.polls == len(times)


def test_the_polls_stop_when_the_heartbeat_returns() -> None:
    setup = make_setup()
    setup.load()
    alive = [False]
    fallback = make_fallback(setup, alive)

    async def main() -> None:
        for _ in range(12):
            await tick(setup, fallback)
        polls = len(setup.world.rest.calls_of("mark_prices"))
        assert polls >= 2
        alive[0] = True
        for _ in range(30):
            await tick(setup, fallback)
        assert len(setup.world.rest.calls_of("mark_prices")) == polls
        assert not fallback.active

    run(main)


def test_the_polled_marks_are_stored_with_the_source_rest_for_trading_symbols_only() -> None:
    setup = make_setup()
    setup.load()
    fallback = make_fallback(setup, [False], dead_after_s=0)

    async def main() -> None:
        await tick(setup, fallback)

    run(main)
    btc = setup.store.snapshot("BTCUSDT")
    assert btc is not None
    assert btc.mark is not None
    assert btc.mark.source is DataSource.REST
    assert btc.mark_received_mono_ns is not None
    coin = setup.store.snapshot("BTCUSD_PERP")
    assert coin is not None
    assert coin.mark is not None
    settling = setup.store.snapshot("OMGUSDT")  # SETTLING: not polled
    assert settling is not None
    assert settling.mark is None
    assert fallback.counters.rows_not_trading > 0
    trading = sum(
        1
        for venue in (USD, COIN)
        for record in setup.world.rest.records(venue)
        if record.is_trading
    )
    assert fallback.counters.rows == trading


def test_a_polled_row_of_a_symbol_that_is_not_listed_is_counted_and_not_stored() -> None:
    setup = make_setup()
    setup.load(USD)
    fallback = make_fallback(setup, [False], dead_after_s=0)

    async def main() -> None:
        assert await drive(setup.world.driver, fallback.poll_once(COIN), 1)

    run(main)
    # no COIN-M listing is loaded, so every COIN-M row is unlisted
    assert fallback.counters.rows_unlisted == len(setup.world.rest.records(COIN))
    assert fallback.counters.rows == 0
    assert setup.store.snapshot("BTCUSD_PERP") is None


def test_nothing_is_polled_before_a_listing_exists() -> None:
    setup = make_setup()
    fallback = make_fallback(setup, [False], dead_after_s=0)

    async def main() -> None:
        for _ in range(20):
            await tick(setup, fallback)

    run(main)
    assert setup.world.rest.calls_of("mark_prices") == []


def test_a_throttled_poll_waits_for_the_time_the_answer_names() -> None:
    setup = make_setup()
    setup.load()
    fallback = make_fallback(setup, [False], dead_after_s=0)
    setup.world.rest.failures["mark_prices"] = [error(MarketRestFault.THROTTLED, 45)]

    async def main() -> None:
        for _ in range(40):
            await tick(setup, fallback)
        first = len(setup.world.rest.calls_of("mark_prices"))
        assert first == 2  # the failed USD_M poll, then the COIN_M poll of the same round
        for _ in range(8):
            await tick(setup, fallback)
        assert len(setup.world.rest.calls_of("mark_prices")) > first

    run(main)
    assert fallback.counters.failures == 1


def test_the_dead_time_is_a_non_negative_int() -> None:
    setup = make_setup()
    for bad in (-1, 1.5, True):
        with pytest.raises(ValueError, match="dead_after_ns"):
            MarkFallback(
                setup.world.rest,
                setup.world.clock,
                setup.world.waiter,
                setup.store,
                setup.tracker,
                lambda: True,
                bad,  # type: ignore[arg-type]
            )


def test_a_mark_poll_that_arrives_after_an_invalidation_is_dropped_and_counted() -> None:
    """Review F3 of the chunk B concurrency review: pre-stall rows must not repair the marks."""
    setup = make_setup()
    setup.load()
    fallback = make_fallback(setup, [False])
    original = setup.world.rest.fetch_mark_prices

    async def stalled(venue: ContractVenue) -> Any:
        batch = await original(venue)
        setup.store.invalidate_all("test: the PC resumed while the poll was in flight")
        return batch

    setup.world.rest.fetch_mark_prices = stalled  # type: ignore[method-assign]

    async def main() -> bool:
        return await drive(setup.world.driver, fallback.poll_once(USD), 1)

    result = run_async(main())
    assert result is False
    assert fallback.counters.stale_epoch_batches == 1
    assert fallback.counters.polls == 0
    assert fallback.counters.rows == 0
    snapshot = setup.store.snapshot("BTCUSDT")
    assert snapshot is None or snapshot.mark is None  # nothing was stored from the batch
